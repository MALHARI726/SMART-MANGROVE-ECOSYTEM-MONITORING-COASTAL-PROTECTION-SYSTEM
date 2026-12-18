import io
import os
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

# Strict Thane Creek, Maharashtra, India AOI bounds [west, south, east, north]
THANE_CREEK_BBOX = [72.92, 19.01, 73.05, 19.22]
THANE_CREEK_WKT = (
    "POLYGON((72.935 19.215, 73.025 19.215, 73.042 19.135, "
    "73.030 19.035, 72.942 19.020, 72.925 19.110, 72.935 19.215))"
)

# Comparable seasonal windows to minimize tidal/phenological bias between years
ANALYSIS_PERIOD_WINDOWS: Dict[str, Tuple[str, str, str]] = {
    "dry_winter": ("01-01", "02-28", "Dry Winter (Jan – Feb)"),
    "pre_monsoon": ("03-01", "05-15", "Pre-Monsoon (Mar – Mid May)"),
    "post_monsoon": ("11-01", "12-31", "Post-Monsoon (Nov – Dec)"),
    "dry_season": ("01-01", "05-15", "Dry Season Composite (Jan – Mid May)"),
}

CDSE_TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
)
CDSE_ODATA_URL = "https://catalogue.dataspace.copernicus.eu/odata/v1/Products"
CDSE_PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"
CDSE_ZIPPER_URL = "https://zipper.dataspace.copernicus.eu/odata/v1/Products"


class SatelliteDataUnavailableError(RuntimeError):
    """Base error for real Copernicus Sentinel-2 acquisition failures."""

    code = "SATELLITE_UNAVAILABLE"

    def __init__(self, message: str, setup_required: bool = False):
        super().__init__(message)
        self.setup_required = setup_required


class CopernicusCredentialsError(SatelliteDataUnavailableError):
    code = "MISSING_CREDENTIALS"

    def __init__(self, message: Optional[str] = None):
        default_msg = (
            "Copernicus Data Space Ecosystem credentials are not configured. "
            "Set COPERNICUS_CLIENT_ID and COPERNICUS_CLIENT_SECRET (recommended for Sentinel Hub Process API) "
            "or COPERNICUS_USERNAME and COPERNICUS_PASSWORD in your .env file to download real Sentinel-2 Level-2A imagery."
        )
        super().__init__(message or default_msg, setup_required=True)


class SatelliteNoImageryError(SatelliteDataUnavailableError):
    code = "NO_IMAGERY_FOUND"


class ExcessiveCloudCoverError(SatelliteDataUnavailableError):
    code = "EXCESSIVE_CLOUD_COVER"


class SatelliteDownloadError(SatelliteDataUnavailableError):
    code = "DOWNLOAD_FAILED"


@dataclass
class Sentinel2Scene:
    product_id: str
    product_name: str
    acquisition_date: str
    cloud_cover_pct: float
    footprint_wkt: str


def build_period_dates(year: int, period_key: str) -> Tuple[str, str, str]:
    if period_key not in ANALYSIS_PERIOD_WINDOWS:
        raise ValueError(f"Unsupported analysis period '{period_key}'.")
    start_mmdd, end_mmdd, label = ANALYSIS_PERIOD_WINDOWS[period_key]
    return f"{year}-{start_mmdd}", f"{year}-{end_mmdd}", label


# Evalscript requesting Sentinel-2 L2A bands needed for NDVI, NDWI, NBR and cloud masking (SCL)
SENTINEL2_BANDS_EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{
      bands: ["B03", "B04", "B08", "B12", "SCL", "dataMask"],
      units: "REFLECTANCE"
    }],
    output: {
      bands: 5,
      sampleType: "FLOAT32"
    }
  };
}

function evaluatePixel(sample) {
  if (sample.dataMask === 0) {
    return [NaN, NaN, NaN, NaN, 0];
  }
  return [sample.B03, sample.B04, sample.B08, sample.B12, sample.SCL];
}
"""

SENTINEL2_RGB_EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{
      bands: ["B02", "B03", "B04", "dataMask"],
      units: "REFLECTANCE"
    }],
    output: {
      bands: 4,
      sampleType: "UINT8"
    }
  };
}

function evaluatePixel(sample) {
  if (sample.dataMask === 0) {
    return [0, 0, 0, 0];
  }
  return [
    Math.min(255, Math.max(0, Math.round(sample.B04 * 2.8 * 255))),
    Math.min(255, Math.max(0, Math.round(sample.B03 * 2.8 * 255))),
    Math.min(255, Math.max(0, Math.round(sample.B02 * 2.8 * 255))),
    255
  ];
}
"""


class CopernicusDataSpaceClient:
    """Client for Copernicus Data Space Ecosystem (CDSE) Sentinel-2 Level-2A acquisition.
    Does NOT use Google Earth Engine. Never fabricates imagery or metrics.
    """

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        timeout_seconds: int = 45,
    ):
        self.client_id = (client_id if client_id is not None else os.getenv("COPERNICUS_CLIENT_ID", "")).strip()
        self.client_secret = (
            client_secret if client_secret is not None else os.getenv("COPERNICUS_CLIENT_SECRET", "")
        ).strip()
        self.username = (username if username is not None else os.getenv("COPERNICUS_USERNAME", "")).strip()
        self.password = (password if password is not None else os.getenv("COPERNICUS_PASSWORD", "")).strip()
        self.timeout = timeout_seconds
        self._cached_token: Optional[str] = None

    def has_process_credentials(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def has_odata_credentials(self) -> bool:
        return bool(self.username and self.password)

    def has_any_credentials(self) -> bool:
        return self.has_process_credentials() or self.has_odata_credentials()

    def get_access_token(self) -> str:
        if not self.has_any_credentials():
            raise CopernicusCredentialsError()

        if self.has_process_credentials():
            payload = {
                "grant_type": "client_credentials",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            }
        else:
            payload = {
                "grant_type": "password",
                "client_id": "cdse-public",
                "username": self.username,
                "password": self.password,
            }

        try:
            resp = requests.post(CDSE_TOKEN_URL, data=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            raise SatelliteDownloadError(
                f"Failed to connect to Copernicus Data Space authentication service: {exc}"
            ) from exc

        if resp.status_code in (401, 403):
            raise CopernicusCredentialsError(
                "Copernicus Data Space rejected the configured credentials. Verify your .env values."
            )
        if not resp.ok:
            raise SatelliteDownloadError(
                f"Copernicus Data Space token endpoint returned HTTP {resp.status_code}: {resp.text[:250]}"
            )

        data = resp.json()
        token = data.get("access_token")
        if not token:
            raise SatelliteDownloadError("Copernicus Data Space response did not include an access token.")
        self._cached_token = token
        return token

    def search_sentinel2_l2a(
        self,
        year: int,
        period_key: str,
        max_cloud_pct: float = 25.0,
        aoi_wkt: str = THANE_CREEK_WKT,
    ) -> List[Sentinel2Scene]:
        start_date, end_date, period_label = build_period_dates(year, period_key)
        odata_filter = (
            "Collection/Name eq 'SENTINEL-2' and "
            "Attributes/OData.CSC.StringAttribute/any(att:att/Name eq 'productType' and att/Value eq 'S2MSI2A') and "
            f"OData.CSC.Intersects(area=geography'SRID=4326;{aoi_wkt}') and "
            f"ContentDate/Start ge {start_date}T00:00:00.000Z and "
            f"ContentDate/Start le {end_date}T23:59:59.999Z"
        )
        params = {
            "$filter": odata_filter,
            "$orderby": "ContentDate/Start asc",
            "$expand": "Attributes",
            "$top": 30,
        }

        try:
            resp = requests.get(CDSE_ODATA_URL, params=params, timeout=self.timeout)
        except requests.RequestException as exc:
            raise SatelliteDownloadError(
                f"Failed to query Copernicus Data Space catalogue for {year}: {exc}"
            ) from exc

        if not resp.ok:
            raise SatelliteDownloadError(
                f"Copernicus Data Space catalogue returned HTTP {resp.status_code} for {year}: {resp.text[:250]}"
            )

        raw_products = resp.json().get("value", [])
        if not raw_products:
            raise SatelliteNoImageryError(
                f"No Sentinel-2 Level-2A scenes found over Thane Creek for {year} ({period_label})."
            )

        parsed: List[Sentinel2Scene] = []
        min_cloud_seen: Optional[float] = None
        for item in raw_products:
            attrs = item.get("Attributes") or []
            cloud = None
            for att in attrs:
                if att.get("Name") == "cloudCover":
                    try:
                        cloud = float(att.get("Value"))
                    except (TypeError, ValueError):
                        cloud = None
                    break
            if cloud is None:
                continue
            min_cloud_seen = cloud if min_cloud_seen is None else min(min_cloud_seen, cloud)
            if cloud <= max_cloud_pct:
                parsed.append(
                    Sentinel2Scene(
                        product_id=str(item.get("Id", "")),
                        product_name=str(item.get("Name", "")),
                        acquisition_date=str((item.get("ContentDate") or {}).get("Start", ""))[:10],
                        cloud_cover_pct=round(cloud, 2),
                        footprint_wkt=str(item.get("Footprint", "")),
                    )
                )

        if not parsed:
            cloud_note = f"{min_cloud_seen:.1f}%" if min_cloud_seen is not None else "unknown"
            raise ExcessiveCloudCoverError(
                f"Sentinel-2 Level-2A scenes exist for {year} ({period_label}), "
                f"but lowest cloud cover ({cloud_note}) exceeds the {max_cloud_pct:.0f}% threshold."
            )

        parsed.sort(key=lambda s: (s.cloud_cover_pct, s.acquisition_date))
        return parsed

    def acquire_period_imagery(
        self,
        year: int,
        period_key: str,
        bbox: List[float],
        max_cloud_pct: float,
        output_dir: Path,
        tag: str,
    ) -> Dict[str, Any]:
        """Acquires real Sentinel-2 Level-2A bands + RGB preview for Thane Creek."""
        if not self.has_any_credentials():
            raise CopernicusCredentialsError()

        output_dir.mkdir(parents=True, exist_ok=True)
        token = self.get_access_token()
        scenes = self.search_sentinel2_l2a(year=year, period_key=period_key, max_cloud_pct=max_cloud_pct)
        best_scene = scenes[0]
        start_date, end_date, period_label = build_period_dates(year, period_key)

        if self.has_process_credentials():
            stack_path = output_dir / f"{tag}_{year}_bands.tif"
            rgb_path = output_dir / f"{tag}_{year}_rgb.png"
            self._fetch_process_geotiff(
                token=token,
                bbox=bbox,
                start_date=f"{start_date}T00:00:00Z",
                end_date=f"{end_date}T23:59:59Z",
                max_cloud_pct=max_cloud_pct,
                evalscript=SENTINEL2_BANDS_EVALSCRIPT,
                mime_type="image/tiff",
                dest_path=stack_path,
            )
            self._fetch_process_geotiff(
                token=token,
                bbox=bbox,
                start_date=f"{start_date}T00:00:00Z",
                end_date=f"{end_date}T23:59:59Z",
                max_cloud_pct=max_cloud_pct,
                evalscript=SENTINEL2_RGB_EVALSCRIPT,
                mime_type="image/png",
                dest_path=rgb_path,
            )
            return {
                "mode": "stacked_geotiff",
                "stack_path": stack_path,
                "rgb_path": rgb_path,
                "scene": best_scene,
                "scenes_count": len(scenes),
                "period_label": period_label,
                "date_range": f"{start_date} to {end_date}",
            }

        # Fallback: Download S2MSI2A .SAFE archive via CDSE OData zipper using username/password
        band_files = self._download_odata_safe_bands(
            token=token,
            scene=best_scene,
            dest_dir=output_dir / f"{tag}_{year}_safe",
        )
        return {
            "mode": "safe_jp2_bands",
            "band_paths": band_files,
            "rgb_path": None,
            "scene": best_scene,
            "scenes_count": len(scenes),
            "period_label": period_label,
            "date_range": f"{start_date} to {end_date}",
        }

    def _fetch_process_geotiff(
        self,
        token: str,
        bbox: List[float],
        start_date: str,
        end_date: str,
        max_cloud_pct: float,
        evalscript: str,
        mime_type: str,
        dest_path: Path,
    ) -> None:
        # Approximate 10m sampling over Thane Creek (~1300 x 2100 px) within Sentinel Hub 2500px cap
        lon_span = abs(bbox[2] - bbox[0])
        lat_span = abs(bbox[3] - bbox[1])
        width = min(2048, max(256, int(round(lon_span / 0.0001))))
        height = min(2048, max(256, int(round(lat_span / 0.0001))))

        payload = {
            "input": {
                "bounds": {
                    "bbox": bbox,
                    "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/4326"},
                },
                "data": [
                    {
                        "type": "sentinel-2-l2a",
                        "dataFilter": {
                            "timeRange": {"from": start_date, "to": end_date},
                            "maxCloudCoverage": int(round(max_cloud_pct)),
                            "mosaickingOrder": "leastCC",
                        },
                    }
                ],
            },
            "output": {
                "width": width,
                "height": height,
                "responses": [
                    {
                        "identifier": "default",
                        "format": {"type": mime_type},
                    }
                ],
            },
            "evalscript": evalscript,
        }
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": mime_type,
        }
        try:
            resp = requests.post(CDSE_PROCESS_URL, json=payload, headers=headers, timeout=max(self.timeout, 90))
        except requests.RequestException as exc:
            raise SatelliteDownloadError(
                f"Failed while downloading Sentinel-2 L2A raster from Copernicus Process API: {exc}"
            ) from exc

        if resp.status_code in (401, 403):
            raise CopernicusCredentialsError(
                "Copernicus Sentinel Hub Process API rejected credentials (HTTP 401/403). "
                "Ensure your CDSE OAuth client ID and secret are valid."
            )
        if not resp.ok or not resp.content:
            raise SatelliteDownloadError(
                f"Copernicus Process API returned HTTP {resp.status_code}: {resp.text[:300]}"
            )

        dest_path.write_bytes(resp.content)

    def _download_odata_safe_bands(
        self,
        token: str,
        scene: Sentinel2Scene,
        dest_dir: Path,
    ) -> Dict[str, Path]:
        dest_dir.mkdir(parents=True, exist_ok=True)
        zip_path = dest_dir / f"{scene.product_id}.zip"
        url = f"{CDSE_ZIPPER_URL}({scene.product_id})/$value"
        headers = {"Authorization": f"Bearer {token}"}

        try:
            with requests.get(url, headers=headers, stream=True, timeout=180) as resp:
                if resp.status_code in (401, 403):
                    raise CopernicusCredentialsError("CDSE rejected download authorization for Sentinel-2 product.")
                if not resp.ok:
                    raise SatelliteDownloadError(
                        f"Failed to download Sentinel-2 product {scene.product_name}: HTTP {resp.status_code}"
                    )
                with open(zip_path, "wb") as fh:
                    for chunk in resp.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            fh.write(chunk)
        except requests.RequestException as exc:
            raise SatelliteDownloadError(f"Network error downloading Sentinel-2 archive: {exc}") from exc

        extracted: Dict[str, Path] = {}
        wanted_suffixes = {
            "B03": "_B03_10m.jp2",
            "B04": "_B04_10m.jp2",
            "B08": "_B08_10m.jp2",
            "B12": "_B12_20m.jp2",
            "SCL": "_SCL_20m.jp2",
            "TCI": "_TCI_10m.jp2",
        }
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for member in zf.namelist():
                    for key, suffix in wanted_suffixes.items():
                        if key not in extracted and member.endswith(suffix):
                            out_file = dest_dir / f"{key}{Path(member).suffix}"
                            out_file.write_bytes(zf.read(member))
                            extracted[key] = out_file
        except zipfile.BadZipFile as exc:
            raise SatelliteDownloadError(f"Corrupted Sentinel-2 SAFE archive downloaded: {exc}") from exc
        finally:
            if zip_path.exists():
                zip_path.unlink(missing_ok=True)

        required = {"B03", "B04", "B08", "B12", "SCL"}
        missing = required - set(extracted.keys())
        if missing:
            raise SatelliteDownloadError(
                f"Downloaded Sentinel-2 product {scene.product_name} is missing bands: {', '.join(sorted(missing))}"
            )
        return extracted

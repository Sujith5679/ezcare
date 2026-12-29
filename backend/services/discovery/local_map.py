"""Read the fingerprinted Core India directory in immutable SQLite mode."""

import json
import math
import re
import time

from ...sources import file_hash, readonly
from .contracts import Listing
from .ranking import distance


class LocalMap:
    @classmethod
    def india_snapshot(cls, receipt):
        result = json.loads(receipt.read_bytes())
        name = result["file"]
        if (
            not re.fullmatch(r"[a-f0-9]{64}\.sqlite3", name)
            or name != result["archive_sha256"] + ".sqlite3"
            or result["license"] != "ODbL-1.0"
            or not 0 <= time.time() - result["retrieved_at"] <= 180 * 86400
        ):
            raise ValueError("Invalid local India directory receipt.")
        path = (receipt.parent / name).resolve(strict=True)
        if (
            not path.is_relative_to(receipt.parent.resolve())
            or not 1 <= path.stat().st_size <= 256 * 1024**2
            or file_hash(path) != result["sha256"]
        ):
            raise ValueError("Local India directory fingerprint changed.")
        return path, result["retrieved_at"] + 180 * 86400

    def __init__(self, receipt):
        snapshot = self.india_snapshot(receipt)
        self.databases = (snapshot,)
        self.expires_at = snapshot[1]

    def lookup(self, preferences):
        origin = preferences.coordinates()
        if not origin or preferences.radius_km is None or self.expires_at <= time.time():
            return []
        terms = (preferences.directory_query or "").casefold().split()
        matches = []
        seen = set()
        for row in self.nearby(origin, preferences.radius_km):
            if (
                row.id in seen
                or row.kind not in preferences.kinds
                or row.latitude is None
                or row.longitude is None
            ):
                continue
            km = distance(origin, (row.latitude, row.longitude))
            if (
                km <= preferences.radius_km
                and all(term in f"{row.name} {' '.join(row.aliases)} {row.address or ''}".casefold() for term in terms)
                and (
                    not preferences.specialty or preferences.specialty in row.specialties
                )
            ):
                matches.append((km, row.id, row))
                seen.add(row.id)
        matches.sort(key=lambda item: item[:2])
        return [row for _, _, row in matches[:64]]

    def nearby(self, origin, radius_km):
        latitude, longitude = origin
        lat_delta = radius_km / 110
        lon_delta = lat_delta / math.cos(math.radians(latitude + lat_delta))
        for path, expiry in self.databases:
            if expiry <= time.time():
                continue
            with readonly(path) as db:
                for (record,) in db.execute(
                    """SELECT record FROM listings WHERE latitude BETWEEN ? AND ?
                       AND longitude BETWEEN ? AND ?""",
                    (
                        latitude - lat_delta,
                        latitude + lat_delta,
                        longitude - lon_delta,
                        longitude + lon_delta,
                    ),
                ):
                    yield Listing.model_validate_json(record)

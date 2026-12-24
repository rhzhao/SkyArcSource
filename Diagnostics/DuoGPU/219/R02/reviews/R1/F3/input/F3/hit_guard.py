"""Focused CPU assertion for a paired city-hit sample, before CityHit loses ID.
The caller supplies the expected frame/ray identity and snapshot. This does not
capture rays or establish that a whole frame was captured.
"""
from dataclasses import dataclass
from typing import Tuple

RGB = Tuple[int, int, int]


@dataclass(frozen=True)
class Sample:
    ray: str  # frame/view/pixel/sample/receiver; identical between arms
    receiver: str  # glass, water_radiance, rayRT
    generations: Tuple[int, ...]  # main, shadow, mirror, AS, hit table, lights
    primitive_id: int  # ordered city hit, not final pixel or material tag
    distance_bits: int
    packed_material: Tuple[int, int, int, int]
    face_bits: RGB
    building_bits: RGB
    winner: str  # city or terrain (later replacement)
    winner_id: int
    winner_distance_bits: int
    pixel_bits: RGB


def compare(ray: str, receiver: str, generation: int, a: Sample, b: Sample) -> None:
    if not ray or receiver not in ("glass", "water_radiance", "rayRT"):
        raise ValueError("unknown expected ray")
    if type(generation) is not int or generation < 0:
        raise ValueError("unknown expected snapshot")
    for s in (a, b):
        if not isinstance(s, Sample) or (s.ray, s.receiver) != (ray, receiver):
            raise ValueError("missing or mismatched sample")
        if s.generations != (generation,) * 6 or any(type(v) is not int for v in s.generations):
            raise ValueError("stale or mixed snapshot")
        if s.winner not in ("city", "terrain"):
            raise ValueError("incomplete winner")
        for v in (s.primitive_id, s.winner_id):
            if type(v) is not int or not 0 <= v < 0xffffffff:
                raise ValueError("missing hit ID")
        if s.winner == "city" and (s.winner_id, s.winner_distance_bits) != (s.primitive_id, s.distance_bits):
            raise ValueError("inconsistent city winner")
        for v in (s.distance_bits, s.winner_distance_bits):
            if type(v) is not int or not 0 < v < 0x7f800000:
                raise ValueError("invalid hit distance")
        for vector, size in ((s.packed_material, 4), (s.face_bits, 3),
                             (s.building_bits, 3), (s.pixel_bits, 3)):
            if not isinstance(vector, tuple) or len(vector) != size or any(
                type(v) is not int or not 0 <= v <= 0xffffffff or (v & 0x7f800000) == 0x7f800000
                for v in vector
            ):
                raise ValueError("expected finite f32 bit patterns")
    for field in Sample.__dataclass_fields__:
        if getattr(a, field) != getattr(b, field):
            raise ValueError(f"{ray} {receiver}: {field} differs")

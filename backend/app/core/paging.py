from dataclasses import dataclass

from fastapi import Query
from pydantic import BaseModel


class Page[T](BaseModel):
    items: list[T]
    total: int


@dataclass(frozen=True)
class Paging:
    limit: int
    offset: int


def paging(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)) -> Paging:
    return Paging(limit, offset)

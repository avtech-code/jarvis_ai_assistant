"""Shared names and interfaces that task parts must agree on.

The contract is created before any worker starts and is read-only.
For example, element ids and file names shared by HTML, CSS, and JavaScript.
"""

from __future__ import annotations

from pydantic import BaseModel
from typing import Optional


class ElementRef(BaseModel):
    """A reference to a DOM element shared between HTML/CSS/JS parts."""

    id: str
    description: str


class Contract(BaseModel):
    """The shared contract for a multi-part task."""

    project: str
    output_dir: str
    files: dict[str, str]  # part_id -> output filename
    elements: list[ElementRef] = []
    entry_point: Optional[str] = None  # main HTML file

    def element_id(self, name: str) -> str:
        """Return the agreed element id for a given name."""
        for el in self.elements:
            if el.id == name:
                return el.id
        return name

    def file_for_part(self, part_id: str) -> Optional[str]:
        """Return the output file for a part."""
        return self.files.get(part_id)

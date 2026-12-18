"""Google Sheets recipient list access."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from googleapiclient.discovery import build

from ..domain import Language, Tone

if TYPE_CHECKING:
    from google.oauth2.credentials import Credentials

    from ..settings import GoogleSettings

# Column layout of the recipient sheet.
HEADER_RANGE = "A:C"
ROW_RANGE_TEMPLATE = "A{row}:G{row}"
SAVED_TEXT_COLUMN = "G"
HEADER_OFFSET = 1  # The sheet has one header row above the data.

COL_FIRST_NAME = 0
COL_LAST_NAME = 1
COL_LAST_NAME_UNUSED = 2
COL_CONTEXT = 3
COL_LANGUAGE = 4
COL_TONE = 5
COL_TEXT = 6


@dataclass
class RecipientRow:
    """One recipient row with its sheet row id and parsed values."""

    row_id: int
    first_name: str
    last_name: str
    context: str
    language: Language
    tone: Tone
    text: str | None

    @property
    def recipient(self) -> str:
        """Return the full recipient name."""
        return f"{self.first_name} {self.last_name}".strip()


class SheetsReader(Protocol):
    """Protocol for reading and writing recipient rows."""

    async def list_recipients(self) -> list[list[str]]:
        """Return the raw recipient rows for display."""
        ...

    async def get_recipient(self, row_id: int) -> RecipientRow:
        """Return one recipient row by sheet row id."""
        ...

    async def save_text(self, row_id: int, text: str) -> None:
        """Write the card text into the saved-text column."""
        ...


def parse_row(row_id: int, values: list[str]) -> RecipientRow:
    """Parse a sheet row, tolerating short rows and free-form language values."""
    padded = list(values) + [""] * (COL_TEXT + 1 - len(values))
    first_name = padded[COL_FIRST_NAME].strip()
    last_name = padded[COL_LAST_NAME].strip()
    context = padded[COL_CONTEXT].strip()
    language = _parse_language(padded[COL_LANGUAGE])
    tone = _parse_tone(padded[COL_TONE])
    text = padded[COL_TEXT].strip() or None
    return RecipientRow(
        row_id=row_id,
        first_name=first_name,
        last_name=last_name,
        context=context,
        language=language,
        tone=tone,
        text=text,
    )


def _parse_language(value: str) -> Language:
    if not value.strip():
        return Language.ENGLISH
    try:
        return Language.from_sheet(value)
    except ValueError:
        return Language.ENGLISH


def _parse_tone(value: str) -> Tone:
    if not value.strip():
        return Tone.INFORMAL
    try:
        return Tone.from_sheet(value)
    except ValueError:
        return Tone.INFORMAL


class SheetsClient:
    """Read and write the recipient spreadsheet with the Google Sheets API."""

    def __init__(self, credentials: Credentials, settings: GoogleSettings) -> None:
        self._settings = settings
        self._service = build("sheets", "v4", credentials=credentials)
        self._sheets = self._service.spreadsheets()

    def _get(self, range_name: str) -> list[list[str]]:
        result = (
            self._sheets.values()
            .get(spreadsheetId=self._settings.spreadsheet_id, range=range_name)
            .execute()
        )
        return list(result.get("values", []))

    def _update(self, range_name: str, values: list[list[str]]) -> None:
        self._sheets.values().update(
            spreadsheetId=self._settings.spreadsheet_id,
            range=range_name,
            valueInputOption="USER_ENTERED",
            body={"values": values},
        ).execute()

    # Blocking calls; the TUI runs these in a thread.
    def list_recipients_sync(self) -> list[list[str]]:
        """Return the raw recipient rows for display."""
        return self._get(HEADER_RANGE)

    def get_recipient_sync(self, row_id: int) -> RecipientRow:
        """Return one recipient row by sheet row id."""
        values = self._get(ROW_RANGE_TEMPLATE.format(row=row_id))
        row = values[0] if values else []
        return parse_row(row_id, list(row))

    def save_text_sync(self, row_id: int, text: str) -> None:
        """Write the card text into the saved-text column."""
        self._update(f"{SAVED_TEXT_COLUMN}{row_id}", [[text]])

    async def list_recipients(self) -> list[list[str]]:
        """Return the raw recipient rows for display, off the event loop."""
        return await asyncio.to_thread(self.list_recipients_sync)

    async def get_recipient(self, row_id: int) -> RecipientRow:
        """Return one recipient row by sheet row id, off the event loop."""
        return await asyncio.to_thread(self.get_recipient_sync, row_id)

    async def save_text(self, row_id: int, text: str) -> None:
        """Write the card text, off the event loop."""
        await asyncio.to_thread(self.save_text_sync, row_id, text)

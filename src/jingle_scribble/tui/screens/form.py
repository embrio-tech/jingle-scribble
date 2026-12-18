"""The card form screen."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Footer, Header, Input, Label, RadioButton, RadioSet

from ...domain import CardRequest, Language, Tone
from .editor import CardEditor

LANGUAGE_LABELS = {
    Language.ENGLISH: "English",
    Language.GERMAN: "German",
    Language.ITALIAN: "Italian",
    Language.FRENCH: "French",
}
TONE_LABELS = {Tone.INFORMAL: "Informal", Tone.FORMAL: "Formal"}


class FormBody(Container):
    """The form body with inputs for one card."""

    BORDER_TITLE = "CARD FORM"

    def compose(self) -> ComposeResult:
        yield Label("Recipient")
        yield Input(placeholder="Who will get the card?", id="recipient")
        yield Label("Context")
        yield Input(placeholder="Tell me something about them", id="context")
        yield Label("Language")
        yield RadioSet(
            *(
                RadioButton(
                    label=label, id=f"language-{value.value}", value=value is Language.ENGLISH
                )
                for value, label in LANGUAGE_LABELS.items()
            ),
            id="language",
        )
        yield Label("Tone")
        yield RadioSet(
            *(
                RadioButton(label=label, id=f"tone-{value.value}", value=value is Tone.INFORMAL)
                for value, label in TONE_LABELS.items()
            ),
            id="tone",
        )
        yield Button("Generate", variant="success", id="generate_card")

    def build_request(self) -> CardRequest:
        """Read the form values into a ``CardRequest``."""
        recipient = self.query_one("#recipient", Input).value.strip()
        context = self.query_one("#context", Input).value.strip()
        return CardRequest(
            recipient=recipient,
            context=context,
            language=self._selected_language(),
            tone=self._selected_tone(),
        )

    def _selected_language(self) -> Language:
        pressed = self.query_one("#language", RadioSet).pressed_button
        if pressed is not None and pressed.id:
            return Language(pressed.id.removeprefix("language-"))
        return Language.ENGLISH

    def _selected_tone(self) -> Tone:
        pressed = self.query_one("#tone", RadioSet).pressed_button
        if pressed is not None and pressed.id:
            return Tone(pressed.id.removeprefix("tone-"))
        return Tone.INFORMAL

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id != "generate_card":
            return
        request = self.build_request()
        if not request.recipient:
            self._notify_error("Enter a recipient before generating a card.")
            return
        editor = self.app.get_screen("editor")
        assert isinstance(editor, CardEditor)
        editor.set_request(request)
        await self.app.push_screen("editor")

    def _notify_error(self, message: str) -> None:
        self.app.notify(message, severity="error", timeout=10)


class CardForm(Screen[None]):
    """The form screen."""

    BINDINGS = [("escape", "go_back", "Back to menu")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield FormBody()
        yield Footer()

    async def action_go_back(self) -> None:
        await self.app.pop_screen()

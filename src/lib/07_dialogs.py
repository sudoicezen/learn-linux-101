# =========================================================================================
# --- DIALOGS: forms, menus, confirmations, text ---
# =========================================================================================
class FormModal(ModalScreen[dict | None]):
    """fields: dicts with kind input (id, label, value, placeholder) | select (id, label, options [(label, value)],
    value) | checkbox (id, label, value) | note (value: markup). validate(values) → error text or None."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, fields: list[dict], ok: str = "OK", variant: str = "primary", validate=None):
        super().__init__()
        self.title_text, self.fields, self.ok, self.variant, self.validate = title, fields, ok, variant, validate

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="modal-box"):
            yield Label(self.title_text, classes="modal-title")
            for f in self.fields:
                k = f["kind"]
                if k == "note":
                    yield Static(f["value"], classes="form-note")
                elif k == "input":
                    yield Label(f["label"])
                    yield Input(value=str(f.get("value", "")), placeholder=f.get("placeholder", ""), id=f"f-{f['id']}")
                elif k == "select":
                    yield Label(f["label"])
                    vals = [v for _l, v in f["options"]]
                    yield Select(f["options"], value=f.get("value") if f.get("value") in vals else vals[0],
                                 allow_blank=False, id=f"f-{f['id']}")
                elif k == "checkbox":
                    yield Checkbox(f["label"], value=bool(f.get("value")), id=f"f-{f['id']}")
            with Horizontal(classes="modal-buttons"):
                yield Button(self.ok, variant=self.variant, id="form-ok")
                yield Button("Cancel", id="form-cancel")

    def collect(self) -> dict:
        out = {}
        for f in self.fields:
            if f["kind"] in ("input", "select", "checkbox"):
                w = self.query_one(f"#f-{f['id']}")
                out[f["id"]] = (w.value.strip() if isinstance(w, Input) else bool(w.value) if isinstance(w, Checkbox)
                                else str(w.value))
        return out

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id != "form-ok":
            self.dismiss(None)
            return
        v = self.collect()
        err = self.validate(v) if self.validate else None
        if err:
            self.app.notify(err, severity="error", timeout=8)
            return
        self.dismiss(v)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.query_one("#form-ok", Button).press()

    def action_cancel(self) -> None:
        self.dismiss(None)


class AgreeModal(ModalScreen[bool]):
    """Before anything that deletes something: what happens, and a box where 'I agree' must be typed."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, title: str, body: str, ok: str = "Continue"):
        super().__init__()
        self.title_text, self.body, self.ok = title, body, ok

    def compose(self) -> ComposeResult:
        with Vertical(id="agree-box"):
            yield Label(f"⚠️  {self.title_text}", id="agree-head")
            with VerticalScroll(id="agree-body"):
                yield Static(Text(self.body))
            yield Label("Type [bold]I agree[/bold] to continue:")
            yield Input(placeholder="I agree", id="agree-input")
            with Horizontal(classes="modal-buttons"):
                yield Button(self.ok, variant="error", id="agree-ok", disabled=True)
                yield Button("Cancel", variant="primary", id="agree-cancel")

    def on_mount(self) -> None:
        self.query_one("#agree-input", Input).focus()

    @staticmethod
    def agreed(text: str) -> bool:
        return re.sub(r"\s+", " ", (text or "").strip().strip('"').lower()) == "i agree"

    def on_input_changed(self, event: Input.Changed) -> None:
        self.query_one("#agree-ok", Button).disabled = not self.agreed(event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if self.agreed(event.value):
            self.dismiss(True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "agree-ok" and self.agreed(self.query_one("#agree-input", Input).value))

    def action_cancel(self) -> None:
        self.dismiss(False)


class MenuModal(ModalScreen[str | None]):
    """A list of choices. items: (label, value); a value of None makes the label a heading."""

    BINDINGS = [Binding("escape", "close", "Close"),
                Binding("down", "app.focus_next", "Next", show=False),
                Binding("up", "app.focus_previous", "Previous", show=False)]

    def __init__(self, items: list[tuple[str, str | None]], title: str = "", focus: str | None = None):
        super().__init__()
        self.items, self.title_text, self.focus_value = items, title, focus

    def compose(self) -> ComposeResult:
        longest = max([len(lbl) for lbl, _v in self.items] + [len(x) for x in self.title_text.splitlines()] + [24])
        with VerticalScroll(id="menu-box") as box:
            box.styles.width = min(longest + 8, 110)
            if self.title_text:
                yield Static(self.title_text, classes="menu-title")
            for lbl, val in self.items:
                if val is None:
                    yield Label(lbl, classes="menu-heading")
                else:
                    b = Button(lbl, classes="menu-item")
                    b.value = val  # type: ignore[attr-defined]
                    yield b

    def on_mount(self) -> None:
        btns = list(self.query(".menu-item"))
        pick = next((b for b in btns if getattr(b, "value", None) == self.focus_value), btns[0] if btns else None)
        if pick is not None:
            pick.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(getattr(event.button, "value", None))

    def on_click(self, event: events.Click) -> None:
        try:
            widget, _ = self.get_widget_at(event.screen_x, event.screen_y)
        except Exception:
            return
        if widget is self:
            self.dismiss(None)

    def action_close(self) -> None:
        self.dismiss(None)


class TextModal(ModalScreen[bool]):
    """Text to read (markdown=True: rendered as Markdown), with Close — or OK/Cancel when ok is given."""

    BINDINGS = [Binding("escape", "close", "Close")]

    def __init__(self, title: str, text: str, markdown: bool = False, ok: str = "", variant: str = "primary"):
        super().__init__()
        self.title_text, self.text, self.markdown, self.ok, self.variant = title, text, markdown, ok, variant

    def compose(self) -> ComposeResult:
        with Vertical(id="text-box"):
            yield Label(self.title_text, classes="modal-title")
            with VerticalScroll(id="text-scroll"):
                yield Markdown(self.text) if self.markdown else Static(Text(self.text))
            with Horizontal(classes="modal-buttons"):
                if self.ok:
                    yield Button(self.ok, variant=self.variant, id="text-ok")
                    yield Button("Cancel", id="text-close")
                else:
                    yield Button("Close", variant="primary", id="text-close")

    def on_mount(self) -> None:
        self.query_one("#text-ok" if self.ok else "#text-close", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(event.button.id == "text-ok")

    def action_close(self) -> None:
        self.dismiss(False)



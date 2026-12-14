"""
Helpers for Django admin form tests: POST data that mirrors a change form
exactly as it is rendered, so a test keeps working when fields are added to
or removed from the form.
"""

from typing import Any

from django import forms


def change_url(obj: Any) -> str:
    meta = obj._meta
    return f"/admin/{meta.app_label}/{meta.model_name}/{obj.pk}/change/"


def rendered_form(client: Any, url: str) -> forms.ModelForm:
    response = client.get(url)
    assert response.status_code == 200
    return response.context["adminform"].form


def form_post_data(form: forms.ModelForm) -> dict[str, Any]:
    """The values the form shows, in the shape the browser would send them."""
    data: dict[str, Any] = {"_save": "Save"}
    for name, field in form.fields.items():
        value = form[name].value()
        widget = getattr(field.widget, "widget", field.widget)  # admin's related-field wrapper
        if isinstance(widget, forms.MultiWidget):  # split date and time
            parts = widget.decompress(value) if value is not None else []
            for index in range(len(widget.widgets)):
                part = parts[index] if index < len(parts) else None
                data[f"{name}_{index}"] = "" if part is None else str(part)
        elif value is None:
            data[name] = ""
        elif isinstance(value, bool):
            if value:
                data[name] = "on"
        else:
            data[name] = value
    return data

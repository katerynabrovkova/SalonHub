"""
Helpers for Django admin form tests: POST data that mirrors a change form
exactly as it is rendered, so a test keeps working when fields are added to
or removed from the form.

A change page with inlines (the Salon's opening hours) is submitted with
every inline's management form and rendered rows, as the browser sends them;
without them Django refuses the whole save ("ManagementForm data is
missing").
"""

from typing import Any

from django import forms


def change_url(obj: Any) -> str:
    meta = obj._meta
    return f"/admin/{meta.app_label}/{meta.model_name}/{obj.pk}/change/"


def rendered_form(client: Any, url: str) -> forms.ModelForm:
    """The page's main form. It carries the page's inline formsets (their
    management forms and rendered rows) for form_post_data to submit too."""
    response = client.get(url)
    assert response.status_code == 200
    form = response.context["adminform"].form
    form._inline_post_data = _inline_post_data(response)
    return form


def form_post_data(form: forms.ModelForm) -> dict[str, Any]:
    """The values the form shows, in the shape the browser would send them,
    plus the page's inlines when the form came from rendered_form."""
    data: dict[str, Any] = {"_save": "Save"}
    data.update(_field_values(form, prefixed=False))
    data.update(getattr(form, "_inline_post_data", {}))
    return data


def _inline_post_data(response: Any) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for inline in response.context["inline_admin_formsets"]:
        formset = inline.formset
        data.update(_field_values(formset.management_form, prefixed=True))
        for form in formset.forms:
            data.update(_field_values(form, prefixed=True))
    return data


def _field_values(form: forms.BaseForm, *, prefixed: bool) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for name, field in form.fields.items():
        key = form.add_prefix(name) if prefixed else name
        value = form[name].value()
        widget = getattr(field.widget, "widget", field.widget)  # admin's related-field wrapper
        if isinstance(widget, forms.MultiWidget):  # split date and time
            parts: list[Any] = widget.decompress(value) if value is not None else []
            for index in range(len(widget.widgets)):
                part = parts[index] if index < len(parts) else None
                data[f"{key}_{index}"] = "" if part is None else str(part)
        elif value is None:
            data[key] = ""
        elif isinstance(value, bool):
            if value:
                data[key] = "on"
        else:
            data[key] = value
    return data

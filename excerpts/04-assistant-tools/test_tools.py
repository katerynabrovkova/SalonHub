# Original path: backend/tests/test_ai_assistant_tools.py
# ...

pytestmark = pytest.mark.django_db

# ...


def test_list_services_returns_only_the_bound_salons_active_services(
    salon, other_salon, service_category, service
):
    _make_service(salon, service_category, name={"en": "Old service"}, is_active=False)
    with tenant_context(other_salon.id):
        other_category = ServiceCategory.objects.create(salon=other_salon, name={"en": "Nails"})
    _make_service(other_salon, other_category, name={"en": "Other salon service"})

    with tenant_context(salon.id):
        result = list_services(lang="en")

    assert [item["id"] for item in result["services"]] == [service.id]


# ...


@pytest.mark.parametrize("tool_name", sorted(TOOLS))
def test_tool_without_tenant_context_raises(tool_name, request):
    _spec, function = TOOLS[tool_name]
    # ...

    with pytest.raises(TenantContextMissingError):
        function(lang="en", **arguments)


# ...


def test_get_specialist_info_other_salons_id_is_not_found_like_a_missing_id(salon, other_salon):
    elsewhere = _make_specialist(other_salon, name="Elsewhere")

    with tenant_context(salon.id):
        other_salon_result = get_specialist_info(lang="en", specialist_id=elsewhere.id)
        missing_result = get_specialist_info(lang="en", specialist_id=elsewhere.id + 1000)

    assert other_salon_result == {"error": "not_found"}
    assert other_salon_result == missing_result


# ...


def test_registry_has_exactly_the_five_tools_and_no_salon_parameter():
    assert set(TOOLS) == {
        "list_services",
        "get_specialist_info",
        "get_salon_info",
        "get_faq",
        "check_availability",
    }
    for name, (spec, _function) in TOOLS.items():
        assert spec.name == name
        for parameter in spec.parameters.get("properties", {}):
            assert "salon" not in parameter.lower()


# ...

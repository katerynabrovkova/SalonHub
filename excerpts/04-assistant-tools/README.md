# Assistant tools

**Problem.** The AI model gets the salon's data by calling tools, and it chooses the arguments. A wrong or manipulated argument must not open the data of another salon.

**Solution.** In [`tools.py`](tools.py):
- No tool has a salon argument. The salon comes only from the current request, so the model cannot choose it.
- The queries go through the same filtered managers as the rest of the project (see [tenant isolation](../01-tenant-isolation/)).
- An id from another salon gets the same answer as an id that does not exist, so the model cannot even learn that it exists.
- Prices and deposits are calculated by the backend and given to the model as ready text.

**What the tests prove.** In [`test_tools.py`](test_tools.py):
- The list of services has only the active services of the current salon.
- Every tool in the registry raises an error if no salon is bound.
- A specialist of another salon is "not found", exactly like a missing one.
- No tool in the registry has a parameter with "salon" in its name, and a new one cannot be added there without changing this test.

**Not shown.**
- The `TOOLS` registry with its five read-only tools, the separate tool that proposes a booking, and the texts written for the model.
- `_name` and `resolve_for_salon` choose the language of a text. `_format_lang` chooses the format of prices and times.
- `_make_service` and `_make_specialist` create test rows in the given salon.

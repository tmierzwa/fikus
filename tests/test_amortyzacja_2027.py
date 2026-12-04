from test_server import _call


def test_amortyzacja_deadline_only_in_2027_rule():
    result_2026 = _call('get_parameter', {'id': 'zasada.amortyzacja', 'as_of': '2026-12-31'})
    result_2027 = _call('get_parameter', {'id': 'zasada.amortyzacja', 'as_of': '2027-01-01'})
    assert not result_2026.is_error and not result_2027.is_error
    old, new = (result.structured_content for result in (result_2026, result_2027))
    assert old['valid_to'] == '2026-12-31' and new['valid_from'] == '2027-01-01'
    old_steps, new_steps = old['value']['steps'], new['value']['steps']
    assert old_steps[:4] == new_steps[:4] and old_steps[5:] == new_steps[5:]
    assert 'terminu złożenia zeznania' not in old_steps[4]['text']
    assert 'na podstawie ust. 2–5' in new_steps[4]['text']
    assert 'najpóźniej do upływu terminu złożenia zeznania za ten rok' in new_steps[4]['text']
    assert 'miesięcy' in new_steps[4]['text'] and 'Ust. 4 i 5 nie stosuje się' in new_steps[4]['text']
    assert 'nie wyboru innej metody amortyzacji' in new['note']

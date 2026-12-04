from test_server import _call


def test_car_limits_use_retroactive_co2_evidence_for_all_2026():
    for date in ('2026-01-01', '2026-11-29', '2026-11-30', '2027-01-01'):
        result = _call('get_parameter', {'id': 'koszty.samochod.limity', 'as_of': date})
        assert not result.is_error
        data = result.structured_content
        assert data['valid_from'] == '2026-01-01'
        assert data['value'] == {'elektryczny_lub_wodorowy': 225000,
                                 'spalinowy_co2_ponizej_50': 150000, 'spalinowy_co2_od_50': 100000,
                                 'ubezpieczenie': 150000, 'uzytek_mieszany_niekoszt_procent': 25,
                                 'prywatny_koszt_procent': 20}
        note = data['note']
        assert 'centralnej ewidencji pojazdów' in note
        assert 'świadectwem zgodności' in note
        assert 'indywidualnego dopuszczenia pojazdu' in note
        assert 'Dyrektora Transportowego Dozoru Technicznego' in note
        assert 'brak dowodu emisji poniżej 50 g/km' in note
        assert '30 listopada 2026 r.' in note
    older = _call('get_parameter', {'id': 'koszty.samochod.limity', 'as_of': '2025-12-31'})
    assert not older.is_error and not older.structured_content['found']

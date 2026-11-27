from festival_http import Problem, name
from shifts.screen_client import ScreenEvidenceUnavailable, read_screen_sequence


def open_shift(archive, clients, shift_id, primary, secondary):
    shift_id = name(shift_id, '展次号')
    screens = [name(primary, '主屏号'), name(secondary, '侧屏号')]
    if screens[0] == screens[1]:
        raise Problem(422, '开场须指定两个不同的屏')
    existing = archive.get(shift_id)
    if existing is not None:
        if existing['screens'] != screens:
            raise Problem(409, '展次号已登记另一对屏')
        return existing
    if any(screen not in clients for screen in screens):
        raise Problem(422, '请指定值班台已配置的屏')
    try:
        starts = {screen: read_screen_sequence(clients, screen) for screen in screens}
    except ScreenEvidenceUnavailable as exc:
        raise Problem(409, '开场待核', {'reason': str(exc), 'shift_id': shift_id}) from exc
    return archive.record_opening(shift_id, screens, starts)

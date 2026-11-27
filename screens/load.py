from festival_http import Problem, encode
from releases.bundles import select_column
from screens.local_state import black_frame, frame_view, read_guard


def load_screen(store, bundle, column):
    loaded = select_column(bundle, column)
    frame = black_frame(loaded)
    with store.write() as connection:
        if read_guard(connection) is not None:
            raise Problem(409, '本屏接力保护中，暂不受理重装')
        connection.execute(
            'UPDATE screen_state SET loaded = ?, frame = ? WHERE slot = 1',
            (encode(loaded), encode(frame)),
        )
    return frame_view(store.screen_id, loaded, frame)

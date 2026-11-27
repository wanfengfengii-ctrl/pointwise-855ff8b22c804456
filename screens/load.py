from festival_http import encode
from releases.bundles import select_column
from screens.local_state import black_frame, frame_view


def load_screen(store, bundle, column):
    loaded = select_column(bundle, column)
    frame = black_frame(loaded)
    with store.write() as connection:
        connection.execute(
            'UPDATE screen_state SET loaded = ?, frame = ? WHERE slot = 1',
            (encode(loaded), encode(frame)),
        )
    return frame_view(store.screen_id, loaded, frame)

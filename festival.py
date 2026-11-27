import argparse
from urllib.parse import urlsplit

from festival_http import Problem, name
from proofs.forms import serve_editorial
from screens.workbench import serve_screen
from shifts.workbench import serve_shifts


def screen_addresses(assignments):
    addresses = {}
    for assignment in assignments:
        key, equals, address = assignment.partition('=')
        name(key, '屏号')
        target = urlsplit(address)
        if (not equals or key in addresses or target.scheme not in ('http', 'https')
                or not target.hostname or target.username is not None
                or target.path not in ('', '/') or target.query or target.fragment):
            raise ValueError('屏端参数应为不重复的 屏号=http://主机:端口')
        target.port
        addresses[key] = address.rstrip('/')
    if len(addresses) < 2 or len(set(addresses.values())) != len(addresses):
        raise ValueError('须配置至少两个不同的屏端地址')
    return addresses


def main():
    parser = argparse.ArgumentParser(description='河岸社区影展工作台')
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('editorial', 'screen', 'shifts'):
        command = modes.add_parser(mode)
        command.add_argument('--db', required=True)
        command.add_argument('--port', type=int, required=True)
        command.add_argument('--host', default='127.0.0.1')
        if mode == 'screen':
            command.add_argument('--screen', required=True)
        if mode == 'shifts':
            command.add_argument('--screen', action='append', required=True)
    args = parser.parse_args()
    address = (args.host, args.port)
    try:
        if args.mode == 'editorial':
            server = serve_editorial(args.db, address)
        elif args.mode == 'screen':
            server = serve_screen(args.db, args.screen, address)
        else:
            server = serve_shifts(args.db, screen_addresses(args.screen), address)
    except (OSError, ValueError, Problem) as exc:
        parser.error(str(exc))
    with server:
        print(f'{args.mode} 已打开 http://{args.host}:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()

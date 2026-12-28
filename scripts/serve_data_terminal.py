#!/usr/bin/env python3
"""Serve one independent Terminal or App Consultant from deployment configuration."""
import argparse
from pathlib import Path
import copy
import logging
import re
import uuid
import uvicorn


ROUTINE_PATH = re.compile(r'/(?:health|api/ui-version|api/instances/[0-9a-f]{32}(?:/runs)?)(?:\?.*)?'
                          r'|/\S+\.(?:js|mjs|css|map|svg|png|jpe?g|gif|webp|ico|woff2?|ttf)(?:\?.*)?')


class RoutineRequests(logging.Filter):
    """Leaves out of the access log the requests an open Terminal repeats all day and that worked: its polls and the
    page's own files, answered 2xx or 304 to a GET. Problem reports leave the same lines out (packaging/desktop/
    report_tools.py POLLING and STATIC); every other request, failed ones included, is still written (FinMAS #17)."""

    def filter(self, record):
        try:
            _, method, path, _, status = record.args
            routine = method == 'GET' and (200 <= int(status) < 300 or int(status) == 304) and ROUTINE_PATH.fullmatch(path)
        except (TypeError, ValueError):
            return True
        return not routine


def log_config():
    """uvicorn's logging with the date and time on every line, so a log or bug report shows when each thing happened.

    Application warnings (the root logger) use the same format instead of Python's bare fallback. Routine requests
    that worked aren't written (RoutineRequests).
    """
    from uvicorn.config import LOGGING_CONFIG
    config = copy.deepcopy(LOGGING_CONFIG)
    for formatter in config['formatters'].values():
        formatter['fmt'] = '%(asctime)s ' + formatter['fmt']
        formatter['datefmt'] = '%Y-%m-%d %H:%M:%S%z'
    config['root'] = {'handlers': ['default'], 'level': 'WARNING'}
    config['filters'] = {'routine': {'()': RoutineRequests}}
    config['handlers']['access']['filters'] = ['routine']
    return config

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind',choices=['data-terminal','app-consultant'],required=True)
    parser.add_argument('--id',required=True)
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--web-dir',help='Captured UI release for this instance; source edits leave other running views unchanged.')
    parser.add_argument('--mas-manager-state',help="This Terminal's own Retis MAS Manager's state folder: it sees and opens only that "
                        "MAS Manager and its components (default: mas-manager in the Terminal's state folder).")
    args=parser.parse_args()
    # macOS starts a program with room for 256 open files; every browser request, Plaza connection and store file is
    # one, and a Terminal opening a Data Browser ran out. Agents raise theirs the same way.
    from prompits.core.open_file_limit import raise_open_file_limit
    raise_open_file_limit()
    if args.mas_manager_state:
        import os
        from phemacast.network.binding import STATE_ENV
        os.environ[STATE_ENV]=str(Path(args.mas_manager_state).expanduser().resolve())
    if not args.web_dir:
        from attas.data_terminal_phemar.instance_assets import capture_ui
        release=Path.home()/'.local/state/finmas/terminal-ui-releases'/args.id/uuid.uuid4().hex
        args.web_dir=str(capture_ui(release))
    from attas.data_terminal_phemar.runtime import create_app
    uvicorn.run(create_app(args.kind,args.id,args.port,web_dir=args.web_dir),host='127.0.0.1',port=args.port,timeout_graceful_shutdown=20,log_config=log_config())

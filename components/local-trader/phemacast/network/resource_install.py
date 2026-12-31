"""How a program serves itself as a local resource on this computer (`install_local_resource`): the components, local
data sources and Personas. The Terminal finds and calls local resources and serves none, so it ships `service.py`
without this.
"""
from .service import MAX_REQUEST_BYTES, LocalResource


def install_local_resource(app, config, describe, handlers, *, streams=None, views=None, phemas=None,
                           max_request=MAX_REQUEST_BYTES):
    """Serve `app`'s program as a local resource on this computer while the app runs: a `service.LocalResource` that
    starts and stops with it, or None when its config doesn't accept local connections. `max_request` is the largest
    call it takes, in bytes."""
    if not config or not config.get('acceptLocalConnections'):
        return None
    resource = LocalResource(config, describe, handlers, streams=streams, views=views, phemas=phemas, max_request=max_request)
    app.router.add_event_handler('startup', resource.start)
    app.router.add_event_handler('shutdown', resource.close)
    return resource

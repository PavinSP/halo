from tastealign.schema import Event, Pref, assign_ids


def E(t, kind, owner="self", scope="permanent", request=None, **pref):
    """Tiny event factory for tests: E(1, 'update', diet='vegan')."""
    return Event(t=t, kind=kind, owner=owner, scope=scope, request=request or [], pref=Pref(**pref))


def evs(*events):
    return assign_ids(list(events))

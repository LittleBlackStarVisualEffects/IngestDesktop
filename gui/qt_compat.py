"""Small helpers over Qt API differences between versions."""


def refilter(proxy):
    """Re-run a QSortFilterProxyModel's filter after its criteria changed.

    Qt 6.10 deprecates invalidateFilter() in favour of beginFilterChange() /
    endFilterChange(); older PySide6 only has invalidateFilter()."""
    begin = getattr(proxy, "beginFilterChange", None)
    end = getattr(proxy, "endFilterChange", None)
    if begin is not None and end is not None:
        try:
            begin()
            end()
            return
        except TypeError:
            pass
    proxy.invalidateFilter()

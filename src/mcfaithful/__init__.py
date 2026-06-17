"""McFaithful: Xianyu deal finder for McDonald's products."""

__all__ = ["search_xianyu_deals"]


def search_xianyu_deals(*args, **kwargs):
    from .xianyu import search_xianyu_deals as _search_xianyu_deals

    return _search_xianyu_deals(*args, **kwargs)

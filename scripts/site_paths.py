"""Resolve frontend files in the checkout or in a flat published snapshot."""


def site_root(root):
    site = root / 'site'
    return site if site.is_dir() else root

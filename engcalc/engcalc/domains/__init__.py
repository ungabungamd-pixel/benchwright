"""Domain packages. One sub-package per engineering domain, e.g. engcalc/domains/pcb/.

Every sub-package whose name does not start with '_' is loaded automatically by the registry: all of its
modules are imported, every Calculator found at module level is registered, and every tables/*.json file is
loaded as table '<domain>.<file stem>'. Nothing here needs editing when a domain is added.

_template/ is a complete, tested example to copy; it is not loaded into the production registry.
See CONTRIBUTING.md.
"""

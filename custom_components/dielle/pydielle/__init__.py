"""pydielle — independent async client library for Dielle / 4Heat controllers.

Protocol evidence: static analysis of the official Dielle APP 0.9.1
(research/docs/protocol.md, research/docs/findings.md). Behaviour that is
only corroborated by upstream open-source implementations is documented
inline with its evidence source.

The library speaks the local TCP protocol only; it never contacts vendor
cloud services. Read-only operation is the default and write operations are
not implemented at all in this version.
"""

__version__ = "0.1.0"

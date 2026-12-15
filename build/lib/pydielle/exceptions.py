"""Exception hierarchy for pydielle."""


class DielleError(Exception):
    """Base class for all pydielle errors."""


class ConnectionError_(DielleError):
    """Could not connect to the controller."""


class ResponseTimeoutError(DielleError):
    """Controller did not answer within the response timeout."""


class MalformedResponseError(DielleError):
    """Response did not match the known grammar."""


class ProtocolError(DielleError):
    """Controller returned an error frame (REF / ERR / unknown verb)."""


class UnsupportedProtocolError(DielleError):
    """The device/filemap requests a protocol family this library cannot speak."""


class FilemapError(DielleError):
    """A filemap could not be loaded or validated."""


class FilemapValidationError(FilemapError):
    """A filemap failed structural validation; details list the problems."""


class WriteNotSupportedError(DielleError):
    """Write operations are not implemented in pydielle."""

"""Errors raised by the Dolphin API client."""


class DolphinError(Exception):
    """Base error for the Dolphin API."""


class DolphinConnectionError(DolphinError):
    """The Dolphin API could not be reached or did not answer in time."""


class DolphinAuthError(DolphinError):
    """The Dolphin API rejected the login or the API key."""


class DolphinLoginError(DolphinAuthError):
    """The Dolphin API rejected the user name or password."""


class DolphinResponseError(DolphinError):
    """The Dolphin API answered with an error or with unexpected data."""

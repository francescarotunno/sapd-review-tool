"""Errors of the tool.

Every error raised on purpose inherits from ReviewError, so the command line
can print a clear message and stop. The tool never hides an error and never
returns invented data in its place (RNF5).
"""


class ReviewError(Exception):
    """Base class of all the errors that the user should see."""


class SettingsError(ReviewError):
    """The settings file is missing, malformed or incomplete."""


class ImportFormatError(ReviewError):
    """An exported file cannot be read or an entry is not valid."""


class InvalidTransitionError(ReviewError):
    """A screening decision cannot change in the way that was asked."""


class CountsError(ReviewError):
    """The PRISMA counts do not add up or cannot be computed yet."""


class ExportError(ReviewError):
    """An output file cannot be written with the current data."""

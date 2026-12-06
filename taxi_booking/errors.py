"""Exceptions raised by the taxi booking system."""


class TaxiError(Exception):
    """Base class for all expected application errors."""


class ValidationError(TaxiError):
    """Raised when user input is invalid."""


class AuthenticationError(TaxiError):
    """Raised when a username/password combination is not valid."""


class AuthorizationError(TaxiError):
    """Raised when a user is not allowed to perform an action."""


class NotFoundError(TaxiError):
    """Raised when a requested record does not exist."""


class ConflictError(TaxiError):
    """Raised when an action would break a business rule (e.g. driver overlap)."""

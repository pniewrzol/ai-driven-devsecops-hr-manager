class InvalidIdentityToken(Exception):
    """An identity or account reference is invalid or inactive."""


class IdentityProviderUnavailable(Exception):
    """The configured identity provider could not complete a request."""

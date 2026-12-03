class ServiceError(Exception):
    """A business-rule failure raised by the service layer.

    Services stay free of HTTP and DRF; the API's exception handler turns this into
    ``{"error": message}`` with the given status.
    """

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status

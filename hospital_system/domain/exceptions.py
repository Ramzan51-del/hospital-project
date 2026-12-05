class HospitalError(Exception):
    """Base class for expected hospital-domain errors."""


class ValidationError(HospitalError):
    pass


class AppointmentError(HospitalError):
    pass


class InvalidAppointmentError(AppointmentError):
    pass


class ResourceConflictError(AppointmentError):
    pass


class InvalidOperationError(HospitalError):
    pass


class ResourceNotFoundError(HospitalError):
    pass

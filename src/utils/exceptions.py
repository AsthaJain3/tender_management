"""Custom exceptions for GEM Tender Search Tool"""


class GEMTenderError(Exception):
    """Base exception for GEM Tender Search Tool"""
    pass


class NavigationError(GEMTenderError):
    """Raised when navigation to a page fails"""
    pass


class SearchError(GEMTenderError):
    """Raised when search operation fails"""
    pass


class ExtractionError(GEMTenderError):
    """Raised when data extraction fails"""
    pass


class ConfigurationError(GEMTenderError):
    """Raised when configuration is invalid"""
    pass


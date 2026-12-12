"""Нормализация контракта ошибок DRF для всех API платформы."""

from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler as drf_exception_handler


def _detail_as_string(value):
    if isinstance(value, (list, tuple)):
        return " ".join(str(item) for item in value)
    return str(value)


def _field_errors_as_lists(value):
    """DRF отдаёт ошибки полей списками даже когда код поднял одиночную строку."""
    if isinstance(value, dict):
        return {key: _field_errors_as_lists(item) for key, item in value.items()}
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def normalized_exception_handler(exc, context):
    """Привести validation errors к `{"field": ["..."]}` и строковому `detail`."""
    response = drf_exception_handler(exc, context)
    if response is not None and isinstance(exc, ValidationError):
        if isinstance(response.data, dict):
            response.data = {
                key: _detail_as_string(value) if key == "detail" else _field_errors_as_lists(value)
                for key, value in response.data.items()
            }
        else:
            response.data = {"detail": _detail_as_string(response.data)}
    return response

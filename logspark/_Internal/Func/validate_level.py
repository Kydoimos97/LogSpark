import logging


def validate_level(level: str | int) -> int:
    """
    Validate and normalize a logging level using stdlib registration.

    Accepts either a numeric level or a level name. Only levels that are
    registered with the standard logging module are considered valid.

    - Numeric levels must have a registered name
    - Named levels must resolve to a numeric value; an exact match is tried
      first, then the upper-case form, so ``"info"`` and ``"Info"`` resolve
      to ``INFO``
    - User-registered custom levels are fully supported

    Args:
        level: Logging level as int or registered level name.

    Returns:
        The corresponding numeric logging level.

    Raises:
        KeyError: If the level is not registered with logging.
        TypeError: If the level type is unsupported.
    """
    names = logging.getLevelNamesMapping()

    if isinstance(level, int):
        # Ensure the numeric level is registered
        if level not in names.values():
            raise KeyError(f"Invalid level: {level}")
        return level

    if isinstance(level, str):
        result = names.get(level)
        if result is None:
            result = names.get(level.upper())
        if result is None:
            raise KeyError(f"Invalid level: {level}")
        return result

    raise TypeError(f"Invalid level type: {type(level)}")

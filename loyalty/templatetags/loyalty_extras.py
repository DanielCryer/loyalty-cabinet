"""Шаблонные теги и фильтры."""

from django import template

register = template.Library()


@register.filter
def add_class(field, css):
    """Добавляет CSS-класс к виджету поля формы."""
    return field.as_widget(attrs={"class": css})


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Меняет отдельные GET-параметры, сохраняя остальные (для пагинации)."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            query.pop(key, None)
        else:
            query[key] = value
    return query.urlencode()


@register.filter
def ru_plural(number, forms):
    """Склонение: 1 балл, 2 балла, 5 баллов. forms = 'балл,балла,баллов'."""
    try:
        number = abs(int(number))
    except (TypeError, ValueError):
        return forms.split(",")[0]
    one, few, many = (forms.split(",") + ["", "", ""])[:3]
    if number % 10 == 1 and number % 100 != 11:
        return one
    if 2 <= number % 10 <= 4 and not 12 <= number % 100 <= 14:
        return few
    return many

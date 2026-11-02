from django import template

register = template.Library()

@register.filter
def initials(full_name):
    if not full_name:
        return "—"
    
    parts = full_name.strip().split()
    
    # Если одно слово (только фамилия)
    if len(parts) == 1:
        return parts[0]
    
    # Если два слова (Фамилия Имя)
    if len(parts) == 2:
        return f"{parts[1][0]}. {parts[0]}"
    
    # Если три слова (Фамилия Имя Отчество)
    # Берем ФАМИЛИЮ целиком (parts[0]) и инициалы (parts[1][0], parts[2][0])
    return f"{parts[1][0]}.{parts[2][0]}. {parts[0]}"
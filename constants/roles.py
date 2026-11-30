# constants/roles.py
# Единое место для определения ролей и прав.

# Список всех ролей пользователей в системе
ALL_ROLES = {"boss", "manager", "support", "investor", "guest"}

# Роли, которым разрешён вход в админ-панель
ADMIN_ROLES = {"boss", "manager", "support"}

# Роли с расширенными правами (могут управлять другими пользователями)
POWER_ADMIN_ROLES = {"boss", "manager"}

# Особая роль супер-админа
SUPER_ADMIN_ROLE = "boss"

"""Permissions shared by post editing and deletion."""


def can_manage_post(user_id, owner_id, is_admin):
    return is_admin or user_id == owner_id

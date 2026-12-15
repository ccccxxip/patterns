from Src.Core.base_model import base_model
from Src.Core.common import common


class reference_index:
    """
    Обратный индекс ссылочной целостности доменных сущностей
    Собирает связи между объектами через рефлексию
    """

    def __init__(self) -> None:
        """Инициализирует словарь обратных связей"""
        self.__index: dict = {}

    def build(self, data: dict) -> None:
        """Перестраивает обратный индекс зависимостей по коллекциям хранилища"""
        self.__index.clear()
        roots = [
            item for items in data.values() for item in items
            if isinstance(item, base_model)
        ]
        known_ids = {str(item.id).strip() for item in roots}
        seen_roots: set[str] = set()

        for root in roots:
            self._index_root(root, known_ids, seen_roots)

    def _index_root(self, root: base_model, known_ids: set, seen_roots: set) -> None:
        """Индексирует все зависимости одной корневой доменной сущности"""
        root_id = str(root.id).strip()
        if root_id in seen_roots:
            return

        seen_roots.add(root_id)
        self._collect_fields(root, root, known_ids, seen_roots, set())

    def _collect_fields(self, source: base_model, root: base_model, known_ids: set,
                        seen_roots: set, seen_nested: set) -> None:
        """Рекурсивно собирает ссылки на доменные модели через свойства объекта"""
        if id(source) in seen_nested:
            return
        seen_nested.add(id(source))

        for field_name in common.get_fields(source):
            value = getattr(source, field_name, None)
            if isinstance(value, base_model):
                self._register_reference(source, field_name, value, root, known_ids, seen_roots)
            elif isinstance(value, (list, tuple)):
                self._collect_sequence(value, root, known_ids, seen_roots, seen_nested)

    def _collect_sequence(self, items: list | tuple, root: base_model, known_ids: set,
                          seen_roots: set, seen_nested: set) -> None:
        """Обходит составные коллекции внутри модели"""
        for element in items:
            if not isinstance(element, base_model):
                continue

            elem_id = str(element.id).strip()
            if elem_id in known_ids:
                if elem_id != str(root.id).strip():
                    self._add(elem_id, root, f"Сущность '{root.name}' ссылается на '{element.name}'")
                continue

            self._collect_fields(element, root, known_ids, seen_roots, seen_nested)

    def _register_reference(self, source: base_model, field_name: str, target: base_model,
                            root: base_model, known_ids: set, seen_roots: set) -> None:
        """Регистрирует связь между корневой сущностью и целевым доменным объектом"""
        target_id = str(target.id).strip()
        if target_id == str(root.id).strip():
            return

        field_title = common.get_field_title(source, field_name)
        item_note = f" (элемент '{source.name}')" if source is not root else ""
        description = f"Сущность '{root.name}'{item_note} использует '{target.name}' ({field_title})"
        self._add(target_id, root, description)

        # Если ссылка ведет на вложенную составную сущность не из верхнего списка, индексируем ее
        if target_id not in known_ids and self._has_nested_collections(target):
            self._index_root(target, known_ids, seen_roots)

    @staticmethod
    def _has_nested_collections(entity: base_model) -> bool:
        """Проверяет, содержит ли модель списочные свойства с вложенными сущностями"""
        return any(
            isinstance(getattr(entity, name, None), (list, tuple))
            for name in common.get_fields(entity)
        )

    def _add(self, target_id: str, owner: base_model, description: str) -> None:
        """Добавляет запись о зависимости в обратный индекс"""
        tid = str(target_id).strip()
        self.__index.setdefault(tid, []).append((owner, description))

    @staticmethod
    def _can_observer_release(owner: object, entity: object, active_observers: list) -> bool:
        """Проверяет, является ли связанный объект активным наблюдателем, способным сам очистить связь"""
        is_subscribed = any(handler is owner for handler in active_observers)
        if not is_subscribed or not hasattr(owner, "can_release"):
            return False
        return owner.can_release(entity)

    def get_relations(self, target_id: str, cleanup_entity: object = None, active_observers: list = None) -> list:
        """Возвращает описания зависимостей, блокирующих удаление или изменение сущности"""
        tid = str(target_id).strip()
        entries = self.__index.get(tid, [])
        if cleanup_entity is None or active_observers is None:
            return [desc for _, desc in entries]

        return [
            desc for owner, desc in entries
            if not self._can_observer_release(owner, cleanup_entity, active_observers)
        ]

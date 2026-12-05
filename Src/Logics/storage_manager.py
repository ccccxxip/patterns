from Src.Core.abstract_manager import abstract_manager
from Src.Core.abstract_observer import abstract_observer
from Src.Core.validator import validator, operation_exception
from Src.Core.event_type import event_type
from Src.Core.constants import TRANSACTION_KEY, NOMENCLATURE_KEY, RECIPE_KEY
from Src.Core.log_subsystem import log_subsystem
from Src.Dtos.log_type_enum import log_type_enum
from Src.Models.log_model import log_model
from Src.Logics.observer import observer
from Src.Logics.settings_manager import settings_manager
from Src.Logics.reference_index import reference_index

from Src.Models.warehouse_model import warehouse_model
from Src.Models.nomenclature_group_model import nomenclature_group_model
from Src.Models.unit_model import unit_model
from Src.Models.nomenclature_model import nomenclature_model
from Src.Models.recipe_model import recipe_model


class storage_manager(abstract_manager):
    """
    Менеджер хранилища данных (бд в оперативной памяти)
    Singleton для обеспечения единой точки доступа к сущностям
    Отвечает за первичное наполнение данных при первом запуске программы
    Все стартовые объекты создаются через фабричные методы доменных моделей
    """

    __data: dict = None

    def __new__(cls):
        """
        Singleton: гарантирует создание только одного экземпляра хранилища
        """
        if not hasattr(cls, 'instance'):
            cls.instance = super(storage_manager, cls).__new__(cls)
        return cls.instance

    def __init__(self):
        """
        Инициализация словарей хранилища при первом создании объекта.
        """
        if self.__data is None:
            self.__data = {
                "warehouse": [],
                "unit": [],
                "group": [],
                NOMENCLATURE_KEY: [],
                RECIPE_KEY: [],
                TRANSACTION_KEY: []
            }
            self.__ref_index = reference_index()

    def _ensure_observers(self) -> None:
        """Регистрирует загруженные доменные сущности, выступающие наблюдателями"""
        for items in self.__data.values():
            for item in items:
                if isinstance(item, abstract_observer):
                    observer.add(item)

    def load(self, file_name: str = "") -> None:
        """
        сразу делегирует работу методу генерации данных
        """
        self._is_loaded = self.convert()
        self._ensure_observers()

    def convert(self) -> bool:
        """
        Бизнес-логика первого старта
        Генерирует стартовый набор, если в настройках активен флаг is_first_start.
        """
        set_mgr = settings_manager()

        if set_mgr.settings is not None and set_mgr.settings.is_first_start:

            # Единицы измерения (фабричные методы unit_model)
            # Производные единицы создаются от базовых, которые уже лежат в хранилище

            # Вес
            g = unit_model.create_gram()
            kg = unit_model.create_kilogram(g)
            tsp = unit_model.create_teaspoon(g)

            # Объем
            ml = unit_model.create_milliliter()
            l = unit_model.create_liter(ml)
            tbsp = unit_model.create_tablespoon(ml)

            # Штуки
            pcs = unit_model.create_piece()

            for unit in (g, kg, tsp, ml, l, tbsp, pcs):
                self.add("unit", unit)

            # Группы номенклатуры (фабричные методы nomenclature_group_model)
            ingredients = nomenclature_group_model.create_ingredients()
            raw = nomenclature_group_model.create_raw()
            semi = nomenclature_group_model.create_semi_finished()
            packaging = nomenclature_group_model.create_packaging()
            finished = nomenclature_group_model.create_finished()

            for group in (ingredients, raw, semi, packaging, finished):
                self.add("group", group)

            # Склады
            main_warehouse = warehouse_model("Основной склад", "ул. Гагарина, д. 101")
            self.add("warehouse", main_warehouse)

            # Номенклатура (фабричные методы nomenclature_model, тип задается методом)
            flour = nomenclature_model.create_product("Мука", "Мука пшеничная высший сорт", ingredients, kg)
            sugar = nomenclature_model.create_product("Сахар", "Сахар-песок белый", ingredients, kg)

            chicken = nomenclature_model.create_product("Куриное филе", "Куриное филе охл.", raw, g)
            mushrooms = nomenclature_model.create_product("Шампиньоны свежие", "Шампиньоны свежие", raw, g)
            cream = nomenclature_model.create_product("Сливки 20%", "Сливки 20%", raw, l)
            oil = nomenclature_model.create_product("Масло растительное", "Масло растительное", raw, tbsp)
            garlic = nomenclature_model.create_product("Чеснок", "Чеснок", raw, g)
            salt = nomenclature_model.create_product("Соль", "Соль пищевая", raw, tsp)
            pasta = nomenclature_model.create_product("Паста (феттуччине)", "Паста (феттуччине)", raw, g)
            parmesan = nomenclature_model.create_product("Сыр Пармезан", "Сыр Пармезан", raw, g)

            sauce = nomenclature_model.create_semi_finished("Сливочно-грибной соус", "Сливочно-грибной соус (п/ф)", semi, g)
            box = nomenclature_model.create_packaging("Контейнер крафтовый", "Контейнер крафтовый", packaging, pcs)
            dish = nomenclature_model.create_product("Паста сливочная с курицей", "Паста сливочная с курицей", finished, pcs)

            for item in (flour, sugar, chicken, mushrooms, cream, oil, garlic, salt, pasta, parmesan, sauce, box, dish):
                self.add(NOMENCLATURE_KEY, item)

            # Рецепты (фабричные методы recipe_model)
            sauce_recipe = recipe_model.create_sauce_recipe(sauce, chicken, mushrooms, cream, oil, garlic, salt)
            pasta_recipe = recipe_model.create_pasta_recipe(dish, pasta, sauce_recipe, parmesan, box, g)

            self.add(RECIPE_KEY, sauce_recipe)
            self.add(RECIPE_KEY, pasta_recipe)

            # Складские транзакции (движения номенклатуры)
            from Src.Models.transaction_model import transaction_model
            import datetime

            period_in = datetime.datetime(2026, 11, 1, 10, 0)
            period_out = datetime.datetime(2026, 11, 10, 15, 30)

            for nom in (flour, sugar, chicken, mushrooms, cream, oil, garlic, salt, pasta, parmesan):
                self.add(TRANSACTION_KEY, transaction_model.create_receipt(main_warehouse, nom, nom.unit, 100.0, period_in))
                self.add(TRANSACTION_KEY, transaction_model.create_expense(main_warehouse, nom, nom.unit, 25.0, period_out))

            # Отключаем флаг, чтобы не дублировать данные при следующих запусках
            set_mgr.settings.is_first_start = False

        self.rebuild_index()
        return True

    def rebuild_index(self) -> None:
        """Перестроить обратный индекс ссылочной целостности"""
        if not hasattr(self, "_storage_manager__ref_index") or self.__ref_index is None:
            self.__ref_index = reference_index()
        reference_data = {k: v for k, v in self.__data.items() if k != TRANSACTION_KEY}
        self.__ref_index.build(reference_data)

    def add(self, key: str, item) -> None:
        """
        Безопасное добавление элемента в справочник с защитой от дубликатов

        key: Название справочника (ключ словаря __data)
        item: Добавляемый объект доменной модели
        """
        validator.validate(key, str, field_name="key")

        if key not in self.__data:
            self.__data[key] = []

        # Защита от дубликатов
        if item in self.__data[key]:
            return
        self.__data[key].append(item)
        self._sync_observer(add_item=item)

        # Оповещение наблюдателей
        if key == TRANSACTION_KEY:
            observer.create(
                event_type.warehouse_transaction(),
                log_model(
                    subsystem=log_subsystem.STORAGE,
                    level=log_type_enum.INFO,
                    event=event_type.warehouse_transaction(),
                    message=f"Складская операция: {item}"
                )
            )
            return

        self._log_crud(event_type.create_entity(), f"Создана сущность '{key}': {item.name} (id={item.id})")

    @property
    def data(self) -> dict:
        return self.__data

    @property
    def warehouses(self) -> list:
        return self.__data["warehouse"]

    @property
    def units(self) -> list:
        return self.__data["unit"]

    @property
    def groups(self) -> list:
        return self.__data["group"]

    @property
    def nomenclatures(self) -> list:
        return self.__data[NOMENCLATURE_KEY]

    @property
    def recipes(self) -> list:
        return self.__data[RECIPE_KEY]

    @property
    def transactions(self) -> list:
        return self.__data.get(TRANSACTION_KEY, [])

    @staticmethod
    def transaction_key() -> str:
        """Ключ для транзакций в хранилище"""
        return TRANSACTION_KEY
        
    @staticmethod
    def normalize_key(key: str) -> str:
        """Приводит ключ сущности к стандартному виду (убирает _model, суффиксы и тд)"""
        k = str(key).lower().strip().replace("_model", "")
        aliases = {
            "warehouses": "warehouse",
            "units": "unit",
            "groups": "group",
            "nomenclatures": "nomenclature",
            "recipes": "recipe",
            "transactions": "transaction",
            "6 transaction": "transaction",
        }
        return aliases.get(k, k)

    def get_entities_by_type(self, entity_type: str) -> list:
        """Возвращает список всех сущностей указанного типа"""
        if not self.is_loaded:
            self.load()
        k = self.normalize_key(entity_type)
        return self.__data.get(k, [])

    def get_entity(self, entity_type: str, entity_id: str):
        """Ищет сущность по типу и id (или имени)"""
        items = self.get_entities_by_type(entity_type)
        target = str(entity_id).strip()
        for item in items:
            owner_name = getattr(item, "owner", None) and getattr(item.owner, "name", None)
            if getattr(item, "id", None) == target or getattr(item, "name", None) == target or owner_name == target:
                return item
        return None

    def check_relations(self, entity_type: str, item_id: str, cleanup_entity: object = None) -> list:
        """
        Проверяет ссылочную целостность через обратный индекс
        Возвращает список текстовых описаний найденных связей
        """
        if not self.is_loaded:
            self.load()

        if not hasattr(self, "_storage_manager__ref_index") or self.__ref_index is None:
            self.__ref_index = reference_index()
            self.rebuild_index()

        if cleanup_entity is None:
            return self.__ref_index.get_relations(item_id)

        return self.__ref_index.get_relations(
            item_id,
            cleanup_entity=cleanup_entity,
            active_observers=observer.handlers
        )

    def _resolve_collection_key(self, entity_type: str) -> str:
        """Загружает хранилище (если нужно) и возвращает нормализованный ключ коллекции"""
        if not self.is_loaded:
            self.load()

        k = self.normalize_key(entity_type)
        if k not in self.__data:
            raise operation_exception(f"Неизвестный тип сущности: '{entity_type}'")
        return k

    def _find_existing(self, entity_type: str, item_id: str) -> tuple[str, object]:
        """Находит существующую сущность по типу и id либо выбрасывает исключение"""
        k = self._resolve_collection_key(entity_type)
        existing = self.get_entity(k, item_id)
        if existing is None:
            raise operation_exception(f"Сущность типа '{k}' с id '{item_id}' не найдена")
        return k, existing

    def _ensure_no_relations(self, entity_key: str, item_id: str, error_prefix: str, cleanup_entity: object = None) -> None:
        """Проверяет отсутствие блокирующих зависимостей перед удалением или сменой id"""
        relations = self.check_relations(entity_key, item_id, cleanup_entity=cleanup_entity)
        if relations:
            raise operation_exception(f"{error_prefix}: {'; '.join(relations)}")

    def _sync_observer(self, remove_item: object = None, add_item: object = None) -> None:
        """Обновляет подписку сущностей-наблюдателей при изменении коллекции"""
        if isinstance(remove_item, abstract_observer):
            observer.delete(remove_item)
        if isinstance(add_item, abstract_observer):
            observer.add(add_item)

    def _log_crud(self, ev: event_type, message: str) -> None:
        """Отправляет CRUD-событие логирования в диспетчер наблюдателей"""
        observer.create(
            ev,
            log_model(
                subsystem=log_subsystem.CRUD,
                level=log_type_enum.INFO,
                event=ev,
                message=message
            )
        )

    def add_entity(self, entity_type: str, item) -> object:
        """
        Добавляет доменную сущность с проверкой уникальности id
        """
        k = self._resolve_collection_key(entity_type)
        item_id = getattr(item, "id", None)
        if item_id and any(getattr(existing, "id", None) == item_id for existing in self.__data[k]):
            raise operation_exception(f"Сущность типа '{k}' с id '{item_id}' уже существует")

        self.add(k, item)
        self.rebuild_index()
        return item

    def delete_entity(self, entity_type: str, item_id: str) -> bool:
        """
        Удаляет доменную сущность с контролем ссылочной целостности
        """
        k, existing = self._find_existing(entity_type, item_id)
        self._ensure_no_relations(
            k,
            existing.id,
            f"Запрещено удалять сущность '{k}' с id '{item_id}', так как она связана с другими объектами",
            cleanup_entity=existing
        )

        self.__data[k].remove(existing)
        self._sync_observer(remove_item=existing)
        self._log_crud(event_type.delete_entity(), f"Удалена сущность '{k}': id={item_id}")

        if k == NOMENCLATURE_KEY:
            observer.create(event_type.delete_nomenclature(), existing)

        self.rebuild_index()
        return True

    def update_entity(self, entity_type: str, item_id: str, new_item) -> object:
        """
        Обновляет сущность. Если изменяется id, проверяет отсутствие связей
        """
        k, existing = self._find_existing(entity_type, item_id)
        if getattr(new_item, "id", item_id) != item_id:
            self._ensure_no_relations(
                k,
                item_id,
                f"Запрещено изменять код (id) сущности '{item_id}', так как она связана с другими объектами"
            )

        idx = self.__data[k].index(existing)
        self._sync_observer(remove_item=existing, add_item=new_item)
        self.__data[k][idx] = new_item
        self.rebuild_index()
        self._log_crud(event_type.update_entity(), f"Обновлена сущность '{k}': id={item_id}")
        return new_item

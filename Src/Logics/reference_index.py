from Src.Core.constants import UNIT_KEY, NOMENCLATURE_KEY, RECIPE_KEY
from Src.Models.recipe_model import recipe_model


class reference_index:
    """
    Обратный индекс ссылочной целостности доменных сущностей
    Разделяет зависимости на строгие и каскадные с помощью декларативных правил
    """

    __STRICT: str = "strict"
    __CASCADE: str = "cascade"

    # Таблица прямых связей: ключ коллекции -> кортеж
    __ENTITY_RULES = {
        UNIT_KEY: (
            ("base_unit", "Единица измерения '{item.name}' использует её как базовую единицу", __STRICT, True),
        ),
        NOMENCLATURE_KEY: (
            ("group", "Номенклатура '{item.name}' входит в эту группу", __STRICT, False),
            ("unit", "Номенклатура '{item.name}' использует эту единицу измерения", __STRICT, False),
        ),
        RECIPE_KEY: (
            ("owner", "Рецепт '{item.name}' привязан к этой номенклатуре как владелец", __STRICT, False),
        ),
    }

    # Таблица связей внутри ингредиентов рецепта
    __INGREDIENT_RULES = (
        ("unit", "Рецепт '{recipe.name}' использует эту единицу измерения в ингредиенте '{item.name}'", __STRICT, False),
        ("nomenclature", "Рецепт '{recipe.name}' использует эту номенклатуру в ингредиенте '{item.name}'", __CASCADE, False),
        ("recipe", "Рецепт '{recipe.name}' включает этот рецепт как полуфабрикат", __STRICT, True),
    )

    def __init__(self):
        self.__indexes: dict = {self.__STRICT: {}, self.__CASCADE: {}}

    def build(self, data: dict) -> None:
        """Перестраивает обратные индексы зависимостей по коллекциям хранилища"""
        self.__indexes[self.__STRICT].clear()
        self.__indexes[self.__CASCADE].clear()

        all_recipes = recipe_model.collect_all(data.get(RECIPE_KEY, []))
        collections = {**data, RECIPE_KEY: all_recipes}

        for key, rules in self.__ENTITY_RULES.items():
            for item in collections.get(key, []):
                self._apply_rules(item, rules, {"item": item})

        for recipe in all_recipes:
            for ing in getattr(recipe, "ingredients", []):
                self._apply_rules(ing, self.__INGREDIENT_RULES, {"recipe": recipe, "item": ing}, self_obj=recipe)

    def _apply_rules(self, item: object, rules: tuple, context: dict, self_obj: object = None) -> None:
        """Применяет декларативные правила связей к объекту"""
        guard_owner = self_obj or item
        for attr, template, kind, exclude_self in rules:
            target = getattr(item, attr, None)
            if target is None or (exclude_self and str(target.id) == str(guard_owner.id)):
                continue

            self._add(self.__indexes[kind], target.id, template.format(**context))

    def _add(self, index: dict, target_id: str, description: str) -> None:
        tid = str(target_id).strip()
        index.setdefault(tid, []).append(description)

    def get_relations(self, target_id: str, include_cascade: bool = True) -> list:
        """
        Поиск связей сущности
        include_cascade=False исключает связи, которые очищаются каскадно через Наблюдатель
        """
        tid = str(target_id).strip()
        strict = list(self.__indexes[self.__STRICT].get(tid, []))
        if not include_cascade:
            return strict
        return strict + list(self.__indexes[self.__CASCADE].get(tid, []))

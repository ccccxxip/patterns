from Src.Core.base_model import base_model
from Src.Core.exception import arguments_exception
from Src.Core.validator import validator
from Src.Models.ingredient_model import ingredient_model
from Src.Models.nomenclature_model import nomenclature_model
from Src.Models.unit_model import unit_model


class recipe_model(base_model):
    """
    Доменная модель: Технологическая карта (рецепт)
    Владелец рецепта (owner) - номенклатура: готовое блюдо или полуфабрикат
    Вес Брутто и Нетто рецепта - сумма весов всех ингредиентов
    """

    def __init__(self, name: str, owner: nomenclature_model, preparation_method: str = "", portions: int = 1) -> None:
        """
        Инициализирует рецепт

        name: Наименование рецепта
        owner: Номенклатура, которую получаем по рецепту
        preparation_method: Способ приготовления
        portions: Количество порций (целое число больше 0)
        """
        super().__init__()
        self.name = name
        self.owner = owner
        self.preparation_method = preparation_method
        self.portions = portions
        self._ingredients: list[ingredient_model] = []

    @property
    def owner(self) -> nomenclature_model:
        """Возвращает номенклатуру - владельца рецепта"""
        return self._owner

    @owner.setter
    def owner(self, value: nomenclature_model) -> None:
        """Задаёт владельца рецепта"""
        if not isinstance(value, nomenclature_model):
            raise arguments_exception("owner", "Владелец рецепта должен быть объектом nomenclature_model")

        self._owner = value

    @property
    def preparation_method(self) -> str:
        """Возвращает способ приготовления"""
        return self._preparation_method

    @preparation_method.setter
    def preparation_method(self, value: str) -> None:
        """Задаёт способ приготовления (строка, может быть пустой)"""
        if not isinstance(value, str):
            raise arguments_exception("preparation_method", "Способ приготовления должен быть строкой")

        self._preparation_method = value.strip()

    @property
    def portions(self) -> int:
        """Возвращает количество порций"""
        return self._portions

    @portions.setter
    def portions(self, value: int) -> None:
        """
        Задаёт количество порций

        raises arguments_exception: Если передано не целое число или число <= 0
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise arguments_exception("portions", "Количество порций должно быть целым числом")

        if value <= 0:
            raise arguments_exception("portions", "Количество порций должно быть больше 0")

        self._portions = value

    @property
    def ingredients(self) -> list:
        """Возвращает копию списка ингредиентов (менять состав можно только через add/remove)"""
        return list(self._ingredients)

    def uses_recipe(self, recipe: "recipe_model") -> bool:
        """ Возвращает True, если указанный рецепт входит в этот рецепт (прямо или через вложенные рецепты) """
        for ingredient in self._ingredients:
            sub_recipe = ingredient.recipe
            if sub_recipe is not None and (sub_recipe is recipe or sub_recipe.uses_recipe(recipe)):
                return True

        return False

    def add_ingredient(self, ingredient: ingredient_model) -> None:
        """
        Добавляет ингредиент в рецепт

        raises arguments_exception: Если передан не ingredient_model или рецепт попытались включить сам в себя
        """
        if not isinstance(ingredient, ingredient_model):
            raise arguments_exception("ingredient", "Ингредиент должен быть объектом ingredient_model")

        # Защита от зацикливания: рецепт не может содержать сам себя
        sub_recipe = ingredient.recipe
        if sub_recipe is not None and (sub_recipe is self or sub_recipe.uses_recipe(self)):
            raise arguments_exception("ingredient", "Рецепт не может содержать сам себя")

        self._ingredients.append(ingredient)

    def remove_ingredient(self, ingredient: ingredient_model) -> None:
        """ Удаляет ингредиент из рецепта (если его там нет, ничего не происходит) """
        if ingredient in self._ingredients:
            self._ingredients.remove(ingredient)

    def has_nomenclature(self, nomenclature: nomenclature_model) -> bool:
        """Проверяет, входит ли указанная номенклатура в состав ингредиентов рецепта"""
        validator.validate(nomenclature, nomenclature_model, field_name="nomenclature")
        return any(ing.nomenclature == nomenclature for ing in self._ingredients)

    def remove_nomenclature(self, nomenclature: nomenclature_model) -> list[ingredient_model]:
        """
        Удаляет из состава рецепта все ингредиенты с указанной номенклатурой
        Возвращает список удаленных ингредиентов
        """
        validator.validate(nomenclature, nomenclature_model, field_name="nomenclature")
        to_remove = [ing for ing in self._ingredients if ing.nomenclature == nomenclature]
        for ing in to_remove:
            self.remove_ingredient(ing)
        return to_remove

    def collect_recipes(self, seen: set = None) -> list["recipe_model"]:
        """Возвращает сам рецепт и все вложенные рецепты-полуфабрикаты без дубликатов"""
        visited = seen if seen is not None else set()
        if self.id in visited:
            return []

        visited.add(self.id)
        result = [self]
        for ingredient in self._ingredients:
            if ingredient.recipe is None:
                continue
            result.extend(ingredient.recipe.collect_recipes(visited))
        return result

    @staticmethod
    def collect_all(recipes: list) -> list["recipe_model"]:
        """Собирает плоский список уникальных рецептов, включая вложенные полуфабрикаты"""
        seen: set[str] = set()
        result: list[recipe_model] = []
        for recipe in recipes:
            result.extend(recipe.collect_recipes(seen))
        return result

    @property
    def total_net_weight(self) -> float:
        """Возвращает общий вес Нетто: сумма Нетто всех ингредиентов"""
        return sum(ing.net_weight for ing in self._ingredients)

    @property
    def total_gross_weight(self) -> float:
        """Возвращает общий вес Брутто: сумма Брутто всех ингредиентов"""
        return sum(ing.gross_weight for ing in self._ingredients)

    @staticmethod
    def create_sauce_recipe(sauce: nomenclature_model, chicken: nomenclature_model, mushrooms: nomenclature_model,
                            cream: nomenclature_model, oil: nomenclature_model, garlic: nomenclature_model,
                            salt: nomenclature_model) -> "recipe_model":
        """
        Фабричный метод: рецепт полуфабриката "Сливочно-грибной соус"
        Рецепт рассчитан на 2 порции соуса

        Количество ингредиентов указано в единицах самой номенклатуры
        (сливки в литрах, масло в столовых ложках, соль в чайных ложках)
        и переводится в базовые единицы через ingredient_model.create()
        """
        recipe = recipe_model(
            "Приготовление соуса", sauce,
            "Обжарить чеснок, курицу и шампиньоны, добавить сливки и соль, тушить 3-4 минуты", 2
        )

        recipe.add_ingredient(ingredient_model.create(chicken, 150, 160))
        recipe.add_ingredient(ingredient_model.create(mushrooms, 100, 110))
        recipe.add_ingredient(ingredient_model.create(cream, 0.15, 0.15))   # 0.15 л -> 150 мл
        recipe.add_ingredient(ingredient_model.create(oil, 2, 2))           # 2 ст.л. -> 30 мл
        recipe.add_ingredient(ingredient_model.create(garlic, 5, 7))        # 1 зубчик: 5 г нетто, 7 г брутто
        recipe.add_ingredient(ingredient_model.create(salt, 0.5, 0.5))      # 0.5 ч.л. -> 3.5 г

        return recipe

    @staticmethod
    def create_pasta_recipe(dish: nomenclature_model, pasta: nomenclature_model, sauce_recipe: "recipe_model",
                            parmesan: nomenclature_model, box: nomenclature_model, gram: unit_model) -> "recipe_model":
        """
        Фабричный метод: рецепт готового блюда "Паста сливочная с курицей"

        Составной рецепт: содержит полуфабрикат (1 порцию соуса по рецепту соуса) и упаковку.
        Расход ингредиентов соуса пересчитывается пропорционально взятому количеству

        dish: Номенклатура готового блюда
        sauce_recipe: Рецепт соуса на 2 порции (его владелец - полуфабрикат)
        gram: Единица "грамм" для веса упаковки
        """
        recipe = recipe_model(
            "Сборка пасты", dish,
            "Отварить пасту до состояния альденте, смешать с соусом, посыпать пармезаном, упаковать", 1
        )

        # В блюдо идет одна порция соуса из двух (219.25 г Нетто)
        sauce_portion = sauce_recipe.total_net_weight / sauce_recipe.portions

        recipe.add_ingredient(ingredient_model.create(pasta, 100, 100))
        # Полуфабрикат: ссылка на рецепт соуса, Брутто считается пропорционально
        recipe.add_ingredient(ingredient_model.create_from_recipe(sauce_recipe, sauce_portion))
        recipe.add_ingredient(ingredient_model.create(parmesan, 30, 32))
        # Упаковка: в Нетто блюда не входит (0), в Брутто 20 г для списания
        recipe.add_ingredient(ingredient_model(box, 0, 20, gram))

        return recipe

    @classmethod
    def create(cls, data: dict, owner: nomenclature_model = None) -> "recipe_model":
        """
        Фабричный метод создания рецепта из словаря данных
        """
        if not isinstance(data, dict):
            raise arguments_exception("data", "Ожидался словарь данных")

        owner_val = owner if owner is not None else data.get("owner")
        name = data.get("name", "")
        prep_method = data.get("preparation_method", "")
        portions = int(data.get("portions", 1))
        item = cls(name=name, owner=owner_val, preparation_method=prep_method, portions=portions)

        if data.get("id"):
            item.id = data["id"]

        # Если в словаре есть список ингредиентов — добавляем их в рецепт
        for ing in data.get("ingredients", []):
            if isinstance(ing, ingredient_model) and ing not in item.ingredients:
                item.add_ingredient(ing)

        return item
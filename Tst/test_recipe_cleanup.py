import pytest
from starlette.testclient import TestClient
import main
from Src.Core.abstract_observer import abstract_observer
from Src.Core.event_type import event_type
from Src.Core.exception import arguments_exception
from Src.Core.validator import operation_exception
from Src.Dtos.log_type_enum import log_type_enum
from Src.Logics.observer import observer
from Src.Logics.recipe_observer import recipe_observer
from Src.Logics.settings_manager import settings_manager
from Src.Logics.storage_manager import storage_manager
from Src.Models.ingredient_model import ingredient_model
from Src.Models.log_model import log_model
from Src.Models.nomenclature_group_model import nomenclature_group_model
from Src.Models.nomenclature_model import nomenclature_model
from Src.Models.recipe_model import recipe_model
from Src.Models.unit_model import unit_model


class capturing_observer(abstract_observer):
    """Наблюдатель для перехвата событий и записей логов в тестах"""

    def __init__(self):
        self.events = []

    def handler(self, event_types: str, params: object = None) -> None:
        self.events.append((event_types, params))


@pytest.fixture
def isolated_storage():
    """Сбрасывает и заново загружает стартовое хранилище до и после теста"""
    def _reset():
        settings_manager().settings.is_first_start = True
        st = storage_manager()
        st._ensure_observers()
        for items in st.data.values():
            items.clear()
        st.load()
        return st

    st = _reset()
    yield st
    _reset()


@pytest.fixture
def capture():
    """Фикстура перехвата событий диспетчера observer"""
    obs = capturing_observer()
    observer.add(obs)
    yield obs
    observer.delete(obs)


def test_recipe_model_has_and_remove_nomenclature():
    """
    Сценарий: Доменная очистка состава рецепта от заданной номенклатуры
    Ожидаемый результат: Удаляются все вхождения номенклатуры, веса Нетто/Брутто пересчитываются
    """
    # Подготовка
    gram = unit_model.create_gram()
    group = nomenclature_group_model.create_raw()
    dish = nomenclature_model.create_product("Салат", "Салат овощной", group, gram)
    tomato = nomenclature_model.create_product("Томат", "Томат свежий", group, gram)
    salt = nomenclature_model.create_product("Соль", "Соль пищевая", group, gram)

    recipe = recipe_model("Салат", dish)
    recipe.add_ingredient(ingredient_model(tomato, 100.0, 110.0, gram))
    recipe.add_ingredient(ingredient_model(salt, 5.0, 5.0, gram))
    recipe.add_ingredient(ingredient_model(tomato, 50.0, 55.0, gram))

    # Действие
    assert recipe.has_nomenclature(tomato) is True
    removed = recipe.remove_nomenclature(tomato)

    # Проверка
    assert len(removed) == 2
    assert recipe.has_nomenclature(tomato) is False
    assert recipe.has_nomenclature(salt) is True
    assert len(recipe.ingredients) == 1
    assert recipe.total_net_weight == pytest.approx(5.0)
    assert recipe.total_gross_weight == pytest.approx(5.0)


def test_recipe_model_remove_nomenclature_invalid_argument_raises():
    """
    Сценарий: Передача некорректного аргумента в remove_nomenclature / has_nomenclature
    Ожидаемый результат: Выбрасывается arguments_exception
    """
    # Подготовка
    gram = unit_model.create_gram()
    group = nomenclature_group_model.create_raw()
    dish = nomenclature_model.create_product("Суп", "Суп", group, gram)
    recipe = recipe_model("Суп", dish)

    # Действие и Проверка
    with pytest.raises(arguments_exception):
        recipe.remove_nomenclature("не номенклатура")

    with pytest.raises(arguments_exception):
        recipe.has_nomenclature(None)


def test_recipe_observer_cleans_recipes_and_logs_event(isolated_storage, capture):
    """
    Сценарий: Обработка события delete_nomenclature наблюдателем recipe_observer
    Ожидаемый результат: Номенклатура удаляется из состава рецептов и создается событие логирования
    """
    # Подготовка
    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    obs = recipe_observer(isolated_storage)
    assert pasta_recipe.has_nomenclature(parmesan) is True

    # Действие
    obs.handler(event_type.delete_nomenclature(), parmesan)

    # Проверка
    assert pasta_recipe.has_nomenclature(parmesan) is False
    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert len(cleanup_logs) == 1
    log_entry = cleanup_logs[0][1]
    assert isinstance(log_entry, log_model)
    assert log_entry.level == log_type_enum.INFO
    assert "Сборка пасты" in log_entry.message
    assert "Сыр Пармезан" in log_entry.message


def test_recipe_observer_ignores_unrelated_events(isolated_storage):
    """
    Сценарий: Вызов recipe_observer.handler с посторонним типом события
    Ожидаемый результат: Наблюдатель игнорирует событие и не изменяет состав рецептов
    """
    # Подготовка
    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    initial_count = len(pasta_recipe.ingredients)
    obs = recipe_observer(isolated_storage)

    # Действие
    obs.handler(event_type.load_settings(), parmesan)

    # Проверка
    assert len(pasta_recipe.ingredients) == initial_count
    assert pasta_recipe.has_nomenclature(parmesan) is True


def test_storage_delete_nomenclature_cleans_recipes_and_logs(isolated_storage, capture):
    """
    Сценарий: Удаление номенклатуры через storage_manager.delete_entity
    Ожидаемый результат: Номенклатура удалена из хранилища и из состава всех рецептов, операция залогирована
    """
    # Подготовка
    chicken = isolated_storage.get_entity("nomenclature", "Куриное филе")
    sauce_recipe = isolated_storage.get_entity("recipe", "Приготовление соуса")
    initial_net = sauce_recipe.total_net_weight
    assert sauce_recipe.has_nomenclature(chicken) is True

    # Действие
    result = isolated_storage.delete_entity("nomenclature", chicken.id)

    # Проверка
    assert result is True
    assert isolated_storage.get_entity("nomenclature", chicken.id) is None
    assert sauce_recipe.has_nomenclature(chicken) is False
    assert sauce_recipe.total_net_weight < initial_net

    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert len(cleanup_logs) == 1
    assert "Приготовление соуса" in cleanup_logs[0][1].message
    assert "Куриное филе" in cleanup_logs[0][1].message


def test_storage_delete_recipe_owner_nomenclature_forbidden(isolated_storage):
    """
    Сценарий: Попытка удалить номенклатуру, являющуюся владельцем рецепта
    Ожидаемый результат: Выбрасывается operation_exception (инвариант владельца рецепта сохранен)
    """
    # Подготовка
    sauce_nom = isolated_storage.get_entity("nomenclature", "Сливочно-грибной соус")

    # Действие и Проверка
    with pytest.raises(operation_exception):
        isolated_storage.delete_entity("nomenclature", sauce_nom.id)


def test_api_delete_nomenclature_cleans_recipe_end_to_end(isolated_storage, capture):
    """
    Сценарий: Сквозная проверка через REST API: GET рецептов -> DELETE номенклатуры -> GET рецептов
    Ожидаемый результат: Статус 200, удаленная номенклатура исчезает из состава рецепта в ответе API
    """
    # Подготовка
    client = TestClient(main.api)
    recipes_before = client.get("/api/entities/recipe").json()
    pasta_before = next(r for r in recipes_before if r["name"] == "Сборка пасты")
    parmesan_ing = next(ing for ing in pasta_before["ingredients"] if ing["name"] == "Сыр Пармезан")
    parmesan_id = parmesan_ing["nomenclature"]["id"]
    initial_ingredients_count = len(pasta_before["ingredients"])

    # Действие
    delete_resp = client.delete(f"/api/entities/nomenclature/{parmesan_id}")
    recipes_after = client.get("/api/entities/recipe").json()
    pasta_after = next(r for r in recipes_after if r["name"] == "Сборка пасты")

    # Проверка
    assert delete_resp.status_code == 200
    assert delete_resp.json().get("result") == "success"
    assert len(pasta_after["ingredients"]) == initial_ingredients_count - 1
    assert all(ing["nomenclature"]["id"] != parmesan_id for ing in pasta_after["ingredients"])
    assert pasta_after["total_net_weight"] < pasta_before["total_net_weight"]

    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert len(cleanup_logs) >= 1


def test_storage_delete_nomenclature_cleans_multiple_recipes(isolated_storage, capture):
    """
    Сценарий: Удаляемая номенклатура входит сразу в несколько рецептов
    Ожидаемый результат: Номенклатура удаляется из каждого затронутого рецепта, все очистки логируются
    """
    # Подготовка
    salt = isolated_storage.get_entity("nomenclature", "Соль")
    sauce_recipe = isolated_storage.get_entity("recipe", "Приготовление соуса")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    gram = isolated_storage.get_entity("unit", "Грамм (г)")
    pasta_recipe.add_ingredient(ingredient_model(salt, 2.0, 2.0, gram))
    isolated_storage.rebuild_index()

    # Действие
    isolated_storage.delete_entity("nomenclature", salt.id)

    # Проверка
    assert sauce_recipe.has_nomenclature(salt) is False
    assert pasta_recipe.has_nomenclature(salt) is False
    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    messages = [e[1].message for e in cleanup_logs]
    assert any("Приготовление соуса" in m for m in messages)
    assert any("Сборка пасты" in m for m in messages)


def test_storage_delete_unused_nomenclature_logs_check(isolated_storage, capture):
    """
    Сценарий: Удаление номенклатуры, не входящей ни в один рецепт
    Ожидаемый результат: Состав рецептов не меняется, операция проверки фиксируется в логе
    """
    # Подготовка
    sugar = isolated_storage.get_entity("nomenclature", "Сахар")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    initial_count = len(pasta_recipe.ingredients)

    # Действие
    result = isolated_storage.delete_entity("nomenclature", sugar.id)

    # Проверка
    assert result is True
    assert len(pasta_recipe.ingredients) == initial_count
    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert len(cleanup_logs) == 1
    assert cleanup_logs[0][1].level == log_type_enum.DEBUG
    assert "совпадений не найдено" in cleanup_logs[0][1].message


def test_update_nomenclature_id_referenced_in_recipe_forbidden(isolated_storage):
    """
    Сценарий: Попытка изменить id номенклатуры, используемой в ингредиентах рецепта
    Ожидаемый результат: Выбрасывается operation_exception (каскад работает только при удалении, смена id запрещена)
    """
    # Подготовка
    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    updated = nomenclature_model.create_product(
        parmesan.name, parmesan.full_name, parmesan.group, parmesan.unit
    )
    updated.id = "changed-parmesan-id"

    # Действие и Проверка
    with pytest.raises(operation_exception):
        isolated_storage.update_entity("nomenclature", parmesan.id, updated)


def test_log_observer_writes_recipe_cleanup_entries_to_file(isolated_storage, tmp_path):
    """
    Сценарий: Проверка реальной записи событий DELETE_NOMENCLATURE и CLEANUP_RECIPE в лог-файл
    Ожидаемый результат: В файле присутствуют читаемые записи
    """
    # Подготовка
    from Src.Logics.log_observer import log_observer
    from Src.Core.constants import LOG_ENCODING

    log_file = tmp_path / "cleanup.log"
    file_logger = log_observer(str(log_file))
    observer.add(file_logger)

    try:
        garlic = isolated_storage.get_entity("nomenclature", "Чеснок")

        # Действие
        isolated_storage.delete_entity("nomenclature", garlic.id)
    finally:
        observer.delete(file_logger)

    # Проверка
    content = log_file.read_text(encoding=LOG_ENCODING)
    assert "[DELETE_ENTITY]" in content
    assert "[DELETE_NOMENCLATURE]" in content
    assert "[CLEANUP_RECIPE]" in content
    assert "Чеснок" in content
    assert "Приготовление соуса" in content
    assert "object at 0x" not in content


def test_recipe_observer_cleans_nested_recipe_not_in_top_level_list(isolated_storage, capture):
    """
    Сценарий: Вложенный рецепт-полуфабрикат не добавлен напрямую в storage.recipes, но входит в основной рецепт
    Ожидаемый результат: Владелец вложенного рецепта защищен от удаления, а его ингредиенты очищаются рекурсивно
    """
    # Подготовка
    gram = isolated_storage.get_entity("unit", "Грамм (г)")
    semi_group = isolated_storage.get_entity("group", "Полуфабрикаты")
    raw_group = isolated_storage.get_entity("group", "Сырье")
    garlic = isolated_storage.get_entity("nomenclature", "Чеснок")
    flour = isolated_storage.get_entity("nomenclature", "Мука")

    butter = nomenclature_model.create_product("Масло сливочное", "Масло сливочное", raw_group, gram)
    butter_sauce_nom = nomenclature_model.create_semi_finished("Чесночное масло", "Чесночное масло (п/ф)", semi_group, gram)
    dish_nom = nomenclature_model.create_product("Брускетта", "Брускетта с чесночным маслом", raw_group, gram)
    isolated_storage.add_entity("nomenclature", butter)
    isolated_storage.add_entity("nomenclature", butter_sauce_nom)
    isolated_storage.add_entity("nomenclature", dish_nom)

    nested_sauce = recipe_model("Соус чесночное масло", butter_sauce_nom)
    nested_sauce.add_ingredient(ingredient_model(butter, 50.0, 50.0, gram))
    nested_sauce.add_ingredient(ingredient_model(garlic, 10.0, 12.0, gram))

    outer_recipe = recipe_model("Приготовление брускетты", dish_nom)
    outer_recipe.add_ingredient(ingredient_model.create_from_recipe(nested_sauce, 30.0))
    outer_recipe.add_ingredient(ingredient_model(flour, 100.0, 100.0, gram))
    isolated_storage.add_entity("recipe", outer_recipe)

    # Действие и Проверка: владелец вложенного рецепта защищен даже без прямой регистрации рецепта в списке
    with pytest.raises(operation_exception):
        isolated_storage.delete_entity("nomenclature", butter_sauce_nom.id)

    # Действие: удаляем ингредиент из вложенного полуфабриката
    result = isolated_storage.delete_entity("nomenclature", butter.id)

    # Проверка
    assert result is True
    assert nested_sauce.has_nomenclature(butter) is False
    assert nested_sauce.has_nomenclature(garlic) is True
    assert nested_sauce.total_net_weight == pytest.approx(10.0)
    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert any("Соус чесночное масло" in e[1].message for e in cleanup_logs)


def test_storage_delete_nomenclature_blocked_when_recipe_observer_unsubscribed(isolated_storage):
    """
    Сценарий: Попытка удалить номенклатуру-ингредиент при отписанном наблюдателе recipe_observer
    Ожидаемый результат: Выбрасывается operation_exception, номенклатура и состав рецепта сохраняются
    """
    # Подготовка
    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    initial_count = len(pasta_recipe.ingredients)
    obs = recipe_observer(isolated_storage)
    observer.delete(obs)

    # Действие и Проверка
    try:
        with pytest.raises(operation_exception):
            storage_manager().delete_entity("nomenclature", parmesan.id)

        assert isolated_storage.get_entity("nomenclature", parmesan.id) is not None
        assert len(pasta_recipe.ingredients) == initial_count
        assert pasta_recipe.has_nomenclature(parmesan) is True
    finally:
        observer.add(obs)


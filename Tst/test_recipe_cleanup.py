import pytest
from starlette.testclient import TestClient
import main
from Src.Core.abstract_observer import abstract_observer
from Src.Core.constants import LOG_ENCODING, TRANSACTION_KEY
from Src.Core.event_type import event_type
from Src.Core.exception import arguments_exception
from Src.Core.validator import operation_exception
from Src.Dtos.log_type_enum import log_type_enum
from Src.Logics.log_observer import log_observer
from Src.Logics.observer import observer
from Src.Logics.reference_index import reference_index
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
        """Инициализирует пустой список перехваченных событий"""
        self.events = []

    def handler(self, event_types: str, params: object = None) -> None:
        """Сохраняет событие и его параметры для проверки в тесте"""
        self.events.append((event_types, params))


@pytest.fixture
def isolated_storage():
    """Сбрасывает и заново загружает стартовое хранилище до и после теста"""
    def _reset():
        """Сбрасывает наблюдателей рецептов и пересоздает стартовые данные"""
        for handler in list(observer.handlers):
            if isinstance(handler, recipe_model):
                observer.delete(handler)
        settings_manager().settings.is_first_start = True
        st = storage_manager()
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


def test_recipe_model_observer_cleanup_and_validation(isolated_storage, capture):
    """
    Сценарий: Доменная очистка состава рецепта, работа recipe_model как наблюдателя и валидация аргументов
    Ожидаемый результат: Удаляются все вхождения номенклатуры с пересчетом весов, чужие события игнорируются, неверные типы отклоняются
    """
    # Подготовка
    gram = unit_model.create_gram()
    group = nomenclature_group_model.create_raw()
    dish = nomenclature_model.create_product("Салат", "Салат овощной", group, gram)
    tomato = nomenclature_model.create_product("Томат", "Томат свежий", group, gram)
    salt = nomenclature_model.create_product("Соль", "Соль пищевая", group, gram)

    salad = recipe_model("Салат", dish)
    salad.add_ingredient(ingredient_model(tomato, 100.0, 110.0, gram))
    salad.add_ingredient(ingredient_model(salt, 5.0, 5.0, gram))
    salad.add_ingredient(ingredient_model(tomato, 50.0, 55.0, gram))

    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")

    # Действие и Проверка: доменные методы, веса и валидация
    assert isinstance(pasta_recipe, abstract_observer)
    assert any(h is pasta_recipe for h in observer.handlers)
    assert len(salad.remove_nomenclature(tomato)) == 2
    assert salad.has_nomenclature(tomato) is False
    assert salad.total_net_weight == pytest.approx(5.0)
    assert salad.total_gross_weight == pytest.approx(5.0)

    with pytest.raises(arguments_exception):
        salad.remove_nomenclature("не номенклатура")
    with pytest.raises(arguments_exception):
        salad.has_nomenclature(None)

    # Действие и Проверка: реакция recipe_model на чужое и целевое события
    initial_count = len(pasta_recipe.ingredients)
    pasta_recipe.handler(event_type.load_settings(), parmesan)
    assert len(pasta_recipe.ingredients) == initial_count

    pasta_recipe.handler(event_type.delete_nomenclature(), parmesan)
    assert pasta_recipe.has_nomenclature(parmesan) is False
    cleanup_logs = [e for e in capture.events if e[0] == event_type.cleanup_recipe()]
    assert len(cleanup_logs) == 1
    assert isinstance(cleanup_logs[0][1], log_model)
    assert cleanup_logs[0][1].level == log_type_enum.INFO
    assert "Сборка пасты" in cleanup_logs[0][1].message


def test_storage_delete_nomenclature_cleans_recipes_and_writes_log(isolated_storage, capture, tmp_path):
    """
    Сценарий: Удаление неиспользуемой номенклатуры и номенклатуры из нескольких рецептов с записью в файл лога
    Ожидаемый результат: Для неиспользуемой - DEBUG, для используемой очищаются все рецепты и пишутся INFO
    """
    # Подготовка
    log_file = tmp_path / "cleanup.log"
    file_logger = log_observer(str(log_file))
    observer.add(file_logger)

    sugar = isolated_storage.get_entity("nomenclature", "Сахар")
    salt = isolated_storage.get_entity("nomenclature", "Соль")
    sauce_recipe = isolated_storage.get_entity("recipe", "Приготовление соуса")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    gram = isolated_storage.get_entity("unit", "Грамм (г)")
    pasta_recipe.add_ingredient(ingredient_model(salt, 2.0, 2.0, gram))
    isolated_storage.rebuild_index()
    initial_sauce_net = sauce_recipe.total_net_weight

    try:
        # Действие: удаляем неиспользуемый сахар и соль из двух рецептов
        assert isolated_storage.delete_entity("nomenclature", sugar.id) is True
        assert isolated_storage.delete_entity("nomenclature", salt.id) is True
    finally:
        observer.delete(file_logger)

    # Проверка: состав рецептов и содержимое файла лога
    assert isolated_storage.get_entity("nomenclature", salt.id) is None
    assert sauce_recipe.has_nomenclature(salt) is False
    assert pasta_recipe.has_nomenclature(salt) is False
    assert sauce_recipe.total_net_weight < initial_sauce_net

    content = log_file.read_text(encoding=LOG_ENCODING)
    assert "[DELETE_ENTITY]" in content
    assert "[DELETE_NOMENCLATURE]" in content
    assert "[CLEANUP_RECIPE]" in content
    assert "[DEBUG]" in content and "совпадений не найдено" in content
    assert "Приготовление соуса" in content and "Сборка пасты" in content
    assert "object at 0x" not in content


def test_recipe_cleans_nested_recipe_not_in_top_level_list(isolated_storage, capture):
    """
    Сценарий: Вложенный рецепт-полуфабрикат не добавлен напрямую в storage.recipes, но входит в основной рецепт
    Ожидаемый результат: Владелец вложенного рецепта защищен от удаления, а его ингредиенты очищаются самим рецептом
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
    for item in (butter, butter_sauce_nom, dish_nom):
        isolated_storage.add_entity("nomenclature", item)

    nested_sauce = recipe_model("Соус чесночное масло", butter_sauce_nom)
    nested_sauce.add_ingredient(ingredient_model(butter, 50.0, 50.0, gram))
    nested_sauce.add_ingredient(ingredient_model(garlic, 10.0, 12.0, gram))

    outer_recipe = recipe_model("Приготовление брускетты", dish_nom)
    outer_recipe.add_ingredient(ingredient_model.create_from_recipe(nested_sauce, 30.0))
    outer_recipe.add_ingredient(ingredient_model(flour, 100.0, 100.0, gram))
    isolated_storage.add_entity("recipe", outer_recipe)

    # Действие и Проверка
    with pytest.raises(operation_exception):
        isolated_storage.delete_entity("nomenclature", butter_sauce_nom.id)

    assert isolated_storage.delete_entity("nomenclature", butter.id) is True
    assert nested_sauce.has_nomenclature(butter) is False
    assert nested_sauce.total_net_weight == pytest.approx(10.0)
    assert any(
        e[0] == event_type.cleanup_recipe() and e[1].level == log_type_enum.INFO and "Соус чесночное масло" in e[1].message
        for e in capture.events
    )


def test_storage_delete_and_update_preserve_integrity(isolated_storage):
    """
    Сценарий: Проверка ограничений целостности при удалении владельца, смене id и отписке рецепта от observer
    Ожидаемый результат: Во всех трех случаях выбрасывается operation_exception, данные остаются без изменений
    """
    # Подготовка
    sauce_nom = isolated_storage.get_entity("nomenclature", "Сливочно-грибной соус")
    parmesan = isolated_storage.get_entity("nomenclature", "Сыр Пармезан")
    pasta_recipe = isolated_storage.get_entity("recipe", "Сборка пасты")
    updated = nomenclature_model.create_product(parmesan.name, parmesan.full_name, parmesan.group, parmesan.unit)
    updated.id = "changed-parmesan-id"

    # Действие и Проверка: запрет удаления владельца рецепта и запрет смены id
    with pytest.raises(operation_exception):
        isolated_storage.delete_entity("nomenclature", sauce_nom.id)
    with pytest.raises(operation_exception):
        isolated_storage.update_entity("nomenclature", parmesan.id, updated)

    # Действие и Проверка: запрет удаления ингредиента при отписанном рецепте
    observer.delete(pasta_recipe)
    try:
        with pytest.raises(operation_exception):
            storage_manager().delete_entity("nomenclature", parmesan.id)
        assert pasta_recipe.has_nomenclature(parmesan) is True
    finally:
        observer.add(pasta_recipe)


def test_reference_index_collects_relations_via_reflection(isolated_storage):
    """
    Сценарий: Построение обратного индекса ссылочной целостности через рефлексию
    Ожидаемый результат: Индекс автоматически находит связи единиц, групп, владельцев и вложенных ингредиентов
    """
    # Подготовка
    gram = isolated_storage.get_entity("unit", "Грамм (г)")
    raw_group = isolated_storage.get_entity("group", "Сырье")
    sauce_nom = isolated_storage.get_entity("nomenclature", "Сливочно-грибной соус")
    sauce_recipe = isolated_storage.get_entity("recipe", "Приготовление соуса")
    idx = reference_index()

    # Действие
    idx.build({k: v for k, v in isolated_storage.data.items() if k != TRANSACTION_KEY})

    # Проверка
    assert len(idx.get_relations(gram.id)) > 0
    assert len(idx.get_relations(raw_group.id)) > 0
    assert any("Приготовление соуса" in msg for msg in idx.get_relations(sauce_nom.id))
    assert any("Сборка пасты" in msg for msg in idx.get_relations(sauce_recipe.id))


def test_api_delete_nomenclature_cleans_recipe_end_to_end(isolated_storage, capture):
    """
    Сценарий: Сквозная проверка через REST API: GET рецептов -> DELETE номенклатуры -> GET рецептов
    Ожидаемый результат: Статус 200, удаленная номенклатура исчезает из состава рецепта в ответе API
    """
    # Подготовка
    client = TestClient(main.api)
    recipes_before = client.get("/api/entities/recipe").json()
    pasta_before = next(r for r in recipes_before if r["name"] == "Сборка пасты")
    parmesan_id = next(ing["nomenclature"]["id"] for ing in pasta_before["ingredients"] if ing["name"] == "Сыр Пармезан")

    # Действие
    delete_resp = client.delete(f"/api/entities/nomenclature/{parmesan_id}")
    recipes_after = client.get("/api/entities/recipe").json()
    pasta_after = next(r for r in recipes_after if r["name"] == "Сборка пасты")

    # Проверка
    assert delete_resp.status_code == 200
    assert delete_resp.json().get("result") == "success"
    assert len(pasta_after["ingredients"]) == len(pasta_before["ingredients"]) - 1
    assert all(ing["nomenclature"]["id"] != parmesan_id for ing in pasta_after["ingredients"])
    assert pasta_after["total_net_weight"] < pasta_before["total_net_weight"]
    assert any(e[0] == event_type.cleanup_recipe() and e[1].level == log_type_enum.INFO for e in capture.events)

from Src.Core.abstract_observer import abstract_observer
from Src.Core.event_type import event_type
from Src.Core.log_subsystem import log_subsystem
from Src.Core.validator import validator
from Src.Dtos.log_type_enum import log_type_enum
from Src.Logics.observer import observer
from Src.Models.log_model import log_model
from Src.Models.nomenclature_model import nomenclature_model
from Src.Models.recipe_model import recipe_model


class recipe_observer(abstract_observer):
    """
    Наблюдатель для каскадной очистки состава рецептов при удалении номенклатуры
    Проверяет каждый рецепт хранилища, удаляет удаленную номенклатуру из ингредиентов
    и логирует выполненную операцию через диспетчер событий
    """

    def __init__(self, storage=None) -> None:
        self.__storage = storage

    @property
    def storage(self):
        """Возвращает менеджер хранилища, привязанный к наблюдателю"""
        if self.__storage is None:
            from Src.Logics.storage_manager import storage_manager
            self.__storage = storage_manager()
        return self.__storage

    def __eq__(self, other: object) -> bool:
        """Два наблюдателя равны, если привязаны к одному хранилищу"""
        if not isinstance(other, recipe_observer):
            return False
        return self.storage is other.storage

    def __log_cleanup(self, level: log_type_enum, message: str) -> None:
        """Отправляет структурированную запись об очистке рецепта в диспетчер событий"""
        observer.create(
            event_type.cleanup_recipe(),
            log_model(
                subsystem=log_subsystem.CRUD,
                level=level,
                event=event_type.cleanup_recipe(),
                message=message
            )
        )

    def handler(self, event_types: str, params: object = None) -> None:
        """
        Обработка события удаления номенклатуры:
        проверяет состав каждого рецепта, удаляет номенклатуру и логирует операцию
        """
        if event_types != event_type.delete_nomenclature():
            return

        validator.validate(params, nomenclature_model, field_name="nomenclature")

        recipes = [
            r for r in recipe_model.collect_all(self.storage.recipes)
            if r.has_nomenclature(params)
        ]
        if not recipes:
            self.__log_cleanup(
                log_type_enum.DEBUG,
                f"Проверка состава рецептов при удалении номенклатуры '{params.name}' (id={params.id}): совпадений не найдено"
            )
            return

        for recipe in recipes:
            removed = recipe.remove_nomenclature(params)
            self.__log_cleanup(
                log_type_enum.INFO,
                f"Из рецепта '{recipe.name}' удалена номенклатура '{params.name}' (id={params.id}, позиций: {len(removed)})"
            )

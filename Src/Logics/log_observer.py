import os
from datetime import datetime
from Src.Core.abstract_observer import abstract_observer
from Src.Core.base_model import base_model
from Src.Core.constants import LOG_DATETIME_FORMAT, LOG_ENCODING, DEFAULT_LOG_PATH
from Src.Core.event_type import event_type
from Src.Core.log_subsystem import log_subsystem
from Src.Dtos.log_type_enum import log_type_enum
from Src.Models.log_model import log_model


class log_observer(abstract_observer):
    """
    Наблюдатель для логирования событий в файл
    """

    # Таблица форматирования доменных моделей: событие -> (подсистема, шаблон сообщения)
    __DOMAIN_EVENT_CONFIG = {
        event_type.delete_nomenclature(): (log_subsystem.CRUD, "Удаление номенклатуры: '{name}' (id={id})"),
    }

    def __init__(self, log_file: str = DEFAULT_LOG_PATH):
        self.__log_file: str = log_file
        self.__ensure_directory()

    def __ensure_directory(self) -> None:
        """Создает директорию для лог-файла, если она не существует"""
        directory = os.path.dirname(self.__log_file)
        if directory and not os.path.exists(directory):
            os.makedirs(directory, exist_ok=True)

    @property
    def log_file(self) -> str:
        """Путь к файлу лога"""
        return self.__log_file

    def __eq__(self, other: object) -> bool:
        """два логгера равны, если пишут в один файл"""
        if isinstance(other, log_observer):
            return self.__log_file == other.log_file
        return False

    def __build_log_entry(self, event_types: str, params: object) -> str:
        """Формирует готовую строку записи журнала по типу переданных параметров"""
        if isinstance(params, log_model):
            return f"{params}\n"

        if isinstance(params, base_model):
            default_cfg = (log_subsystem.SYSTEM, f"{type(params).__name__}: '{{name}}' (id={{id}})")
            subsystem, template = self.__DOMAIN_EVENT_CONFIG.get(event_types, default_cfg)
            entry = log_model(
                subsystem=subsystem,
                level=log_type_enum.INFO,
                event=event_types,
                message=template.format(name=params.name, id=params.id)
            )
            return f"{entry}\n"

        time_str = datetime.now().strftime(LOG_DATETIME_FORMAT)
        param_str = f" | {params}" if params is not None else ""
        ev = getattr(event_types, "value", str(event_types)).upper()
        return f"[{time_str}] [INFO] [SYSTEM] [{ev}]{param_str}\n"

    def handler(self, event_types: str, params: object = None) -> None:
        """
        Форматирование и сохранение в лог-файл
        """
        log_entry = self.__build_log_entry(event_types, params)
        self.__ensure_directory()
        with open(self.__log_file, "a", encoding=LOG_ENCODING) as f:
            f.write(log_entry)

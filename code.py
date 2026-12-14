import requests
import psycopg2
import re
import datetime as dt
import logging
from pathlib import Path
import ast
import os
import google.auth
from googleapiclient.discovery import build


# Функция для подключения по API и получения данных
def download_data(start, end, api_url="https://api.itresume.ru/statistics/"):
    client_key = os.environ.get("GRADER_API_KEY")
    if not client_key:
        logging.error("Не задана переменная окружения GRADER_API_KEY")
        raise RuntimeError("Не задана переменная окружения GRADER_API_KEY")
    params = {
        "client": "Skillfactory",
        "client_key": client_key,
        "start": start,
        "end": end,
    }
    try:
        logging.info("Началось скачивание данных")
        response = requests.get(api_url, params=params, timeout=120)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            message = "API вернул неожиданный формат. Ожидался список попыток"
            logging.error(message)
            raise ValueError(message)
        logging.info(f"Завершено скачивание данных. Количество записей: {len(data)}")
        return data
    except requests.exceptions.Timeout:
        logging.error("Превышено время ожидания ответа от API")
        raise
    except requests.exceptions.ConnectionError as err:
        logging.error(f"Не удалось подключиться к API")
        raise
    except requests.exceptions.HTTPError as err:
        logging.error(f"Сбой соединения. Код: {response.status_code}")
        raise


# Функция для очистки старых логов
def cleanup_old_logs(log_dir):
    limit = dt.date.today() - dt.timedelta(days=2)

    # Проверка дат логов
    for log in log_dir.glob("*.log"):
        try:
            date_log = dt.date.strptime(log.stem, "%Y-%m-%d")
        except ValueError:
            continue
        if date_log < limit:
            log.unlink()


# Функция для проверки валидности значений и записи валидных значений для дальнейшей загрузки в БД
def process_records(data):
    processed_records = []

    for line in data:
        # Проверка валидности user_id
        if "lti_user_id" not in line:
            logging.warning("Попытка пропущена. Отсутствует поле lti_user_id")
            continue
        elif not isinstance(line["lti_user_id"], str):
            logging.warning("Попытка пропущена. Поле lti_user_id не является строкой")
            continue
        elif line["lti_user_id"].strip() == "":
            logging.warning("Попытка пропущена. Поле lti_user_id пустая строка")
            continue
        else:
            user_id = line["lti_user_id"]

        # Проверка валидности attempt_type
        if "attempt_type" not in line:
            logging.warning("Попытка пропущена. Отсутствует поле attempt_type")
            continue
        elif line["attempt_type"] not in ("submit", "run"):
            logging.warning(
                "Попытка пропущена. Поле attempt_type не содержит значение run, submit"
            )
            continue
        else:
            attempt_type = line["attempt_type"]

        # Проверка валидности is_correct
        if "is_correct" not in line:
            logging.warning("Попытка пропушена. Отсутствует поле is_correct")
            continue
        elif attempt_type == "run" and line["is_correct"] is not None:
            logging.warning(
                "Попытка пропушена. Поле is_correct при run содержит некорректные данные"
            )
            continue
        elif attempt_type == "submit" and (
            type(line["is_correct"]) is not int or line["is_correct"] not in (0, 1)
        ):
            logging.warning(
                "Попытка пропущена. Для submit поле is_correct должно быть целым числом 0 или 1"
            )
            continue
        else:
            is_correct = line["is_correct"]

        # Проверка валидности created_at
        if "created_at" not in line:
            logging.warning("Попытка пропушена. Отсутствует поле created_at")
            continue
        elif not isinstance(line["created_at"], str):
            logging.warning("Попытка пропушена. Поле created_at не является строкой")
            continue
        try:
            created_at = dt.datetime.strptime(
                line["created_at"], "%Y-%m-%d %H:%M:%S.%f"
            )
        except ValueError as err:
            logging.warning(f"Попытка пропущена. Некрппектная дата в created_at")
            continue

        # Проверка наличия passback_params
        if "passback_params" not in line:
            logging.warning("Попытка пропушена. Отсутствует поле passback_params")
            continue
        elif not isinstance(line["passback_params"], str):
            logging.warning(
                "Попытка пропушена. Поле passback_params не является строкой"
            )
            continue
        try:
            passback_params_dict = ast.literal_eval(line["passback_params"])
        except (ValueError, SyntaxError) as err:
            logging.warning(
                f"Попытка пропушена. Поле passback_params содержит ошибку {err}"
            )
            continue
        if not isinstance(passback_params_dict, dict):
            logging.warning(
                "Попытка пропушена. passback_params_dict не является словарем"
            )
            continue

        # Проверка валидности oauth_consumer_key
        if "oauth_consumer_key" not in passback_params_dict:
            logging.warning(
                "Попытка пропушена. Отсутствует ключ oauth_consumer_key в словаре passback_params_dict"
            )
            continue
        elif not isinstance(passback_params_dict["oauth_consumer_key"], str):
            logging.warning(
                "Попытка пропушена. Значение поля oauth_consumer_key не является строкой"
            )
            continue
        else:
            oauth_consumer_key = passback_params_dict["oauth_consumer_key"]

        # Проверка валидности lis_result_sourcedid
        if "lis_result_sourcedid" not in passback_params_dict:
            logging.warning(
                "Попытка пропушена. Отсутствует ключ lis_result_sourcedid в словаре passback_params_dict"
            )
            continue
        elif not isinstance(passback_params_dict["lis_result_sourcedid"], str):
            logging.warning(
                "Попытка пропушена. Значение поля lis_result_sourcedid не является строкой"
            )
            continue
        elif passback_params_dict["lis_result_sourcedid"].strip() == "":
            logging.warning(
                "Попытка пропушена. Значение поля lis_result_sourcedid является пустым"
            )
            continue
        else:
            lis_result_sourcedid = passback_params_dict["lis_result_sourcedid"]

        # Проверка равности user_id с окончанием lis_result_sourcedid
        tail_match = re.search(r"\:([^:]+)$", lis_result_sourcedid)
        if tail_match is None:
            logging.warning(
                "Попытка пропущена. В lis_result_sourcedid нет идентификатора после последнего двоеточия"
            )
            continue
        elif user_id != tail_match.group(1):
            logging.warning(
                "Попытка пропущена. lti_user_id не совпадает с идентификатором в конце lis_result_sourcedid"
            )
            continue

        # Проверка валидности lis_outcome_service_url
        lis_outcome_service_url = passback_params_dict.get("lis_outcome_service_url")
        if lis_outcome_service_url is not None:
            if not isinstance(lis_outcome_service_url, str):
                logging.warning(
                    "Попытка пропушена. Значение поля lis_outcome_service_url не является строкой"
                )
                continue
            elif lis_outcome_service_url.strip() == "":
                lis_outcome_service_url = None
            elif re.match(r"https://[^/\s?#]+", lis_outcome_service_url) is None:
                logging.warning(
                    "Попытка пропушена. Значение поля lis_outcome_service_url некорректное"
                )
                continue

        # Сборка данных при отсутствии невалидных значений
        processed_record = {
            "user_id": line["lti_user_id"],
            "attempt_type": line["attempt_type"],
            "is_correct": line["is_correct"],
            "created_at": created_at,
            "oauth_consumer_key": oauth_consumer_key,
            "lis_result_sourcedid": lis_result_sourcedid,
            "lis_outcome_service_url": lis_outcome_service_url,
        }

        processed_records.append(processed_record)

    return processed_records


# Функция для загрузки валидных данных в базу данных
def load_records(processed_records, start, end):
    # Проверка списка на пустоту
    if len(processed_records) == 0:
        logging.info("Данные для загрузки в базу данных отсутствуют")
        return

    # Сохранение start, end как datetime
    start_dt = dt.datetime.strptime(start, "%Y-%m-%d %H:%M:%S.%f")
    end_dt = dt.datetime.strptime(end, "%Y-%m-%d %H:%M:%S.%f")
    records_in_period = []

    # Отбираем попытки за интервал [start, end]
    for line in processed_records:
        if start_dt <= line["created_at"] < end_dt:
            records_in_period.append(line)
    if records_in_period == []:
        logging.info("Данные за указанный выбранный период отсутствуют")
        return

    # Подключение к базе данных
    logging.info("Началось подключение к базе данных")
    connection = psycopg2.connect(
        host="localhost", port="5432", database="grader_project", user="sergejpanfilov"
    )
    cursor = connection.cursor()

    # Удаление и загрузка данных в соответствии с выбранным периодом

    delete_query = """
            DELETE FROM grader_attempts
            WHERE created_at >= %s and created_at < %s
"""

    insert_query = """
            INSERT INTO grader_attempts (user_id, oauth_consumer_key, lis_result_sourcedid, lis_outcome_service_url, is_correct, attempt_type, created_at)
            VALUES (%(user_id)s, %(oauth_consumer_key)s, %(lis_result_sourcedid)s, %(lis_outcome_service_url)s, %(is_correct)s, %(attempt_type)s, %(created_at)s)
    """

    logging.info("Удаляем прежние попытки за выбранный период")
    try:
        cursor.execute(delete_query, (start, end))

        # Загрузка данных в базу данных
        logging.info("Началась загрузка данных в базу данных")
        for line in records_in_period:
            cursor.execute(insert_query, line)
        connection.commit()
        logging.info("Загрузка данных в базу данных завершена")
    except psycopg2.Error:
        logging.error("Не удалось загрузить данные в базу данных")
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


# Функция для получения дневной аналитики из базы данных и запись в google sheets
def export_daily_summary():
    with open("daily_summary.sql", "r", encoding="utf-8") as file:
        select_query = file.read()

    # Подключение к базе данных
    connection = psycopg2.connect(
        host="localhost", port="5432", database="grader_project", user="sergejpanfilov"
    )
    cursor = connection.cursor()

    try:
        cursor.execute(select_query)
        summary_rows = cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

    sheet_rows = [
        [
            "attempt_date",
            "cnt_uniq_user",
            "cnt_all_attempt",
            "cnt_run",
            "cnt_submit",
            "cnt_is_correct",
            "success_rate_pct",
        ]
    ]
    for row in summary_rows:
        date = row[0].isoformat()
        if row[6] is None:
            diff = ""
        else:
            diff = float(row[6])
        sheet_row = [date, row[1], row[2], row[3], row[4], row[5], diff]
        sheet_rows.append(sheet_row)

    spreadsheet_id = os.environ["GRADER_SPREADSHEET_ID"]
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    service = build("sheets", "v4", credentials=credentials)

    write_result = (
        service.spreadsheets()
        .values()
        .update(
            spreadsheetId=spreadsheet_id,
            range="A1",
            valueInputOption="RAW",
            body={"values": sheet_rows},
        )
        .execute()
    )

    logging.info(f'Обновлено ячеек в Google Sheets: {write_result["updatedCells"]}')


def main():
    # Создание папки для логов
    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    # Создание переменной для логов с датой запуска скрипта
    log_filename = f"{log_dir}/{dt.date.today()}.log"

    # Настройка логов
    logging.basicConfig(
        filename=log_filename,
        level=logging.INFO,
        encoding="utf-8",
        format="%(asctime)s | %(levelname)s | %(message)s",
    )
    logging.info("Скрипт запущен")

    # Запуск функции cleanup_old_logs
    cleanup_old_logs(log_dir)

    # Период загрузки данных
    start = "2025-01-01 00:00:00.000000"
    end = "2025-01-10 00:00:00.000000"

    # Создание переменной с данными
    data = download_data(start, end)

    # Запуск функции process_records
    processed_data = process_records(data)

    logging.info(
        f"Данные проверены. Количество валидных значений: {len(processed_data)}. Количество невалидных попыток: {len(data) - len(processed_data)}"
    )

    # Запуск функции load_records
    load_records(processed_data, start, end)

    # Запуск функции fetch_daily_summary
    export_daily_summary()


if __name__ == "__main__":
    main()

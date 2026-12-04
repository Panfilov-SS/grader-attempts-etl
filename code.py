import requests
import psycopg2
import re
import datetime as dt
import logging
from pathlib import Path

# Создание функции подключения по API и получения данных
def download_data(api_url = "https://api.itresume.ru/statistics/"):
    params = {
        'client': 'Skillfactory',
        'client_key': 'M2MGWS',
        'start': '2025-01-01 00:00:00.000000',
        'end': '2025-01-02 00:00:00.000000'
    }
    try:
        logging.info('Началось скачивание данных')
        response = requests.get(api_url, params=params)
        response.raise_for_status()
        data = response.json()
        logging.info(f'Завершено скачивание данных. Количество записей: {len(data)}')
        return data
    except requests.exceptions.ConnectionError as err:
        logging.error(f'Не удалось подключиться к API')
        raise
    except requests.exceptions.HTTPError as err:
        logging.error(f'Сбой соединения. Код: {response.status_code}')
        raise

# Создание переменной для логов с датой запуска скрипта
log_filename = f'logs/{dt.date.today()}.log'
# Настройка логов
logging.basicConfig(
    filename=log_filename,
    level=logging.INFO,
    encoding="utf-8",
    format='%(asctime)s | %(levelname)s | %(message)s'
)
logging.info('Скрипт запущен')

# Добавление функции очистки старых логов
def cleanup_old_logs():
    limit = dt.date.today() - dt.timedelta(days=2)

    # Проверка дат логов
    for log in Path('logs').glob('*.log'):
        date_log = dt.date.strptime(log.stem, '%Y-%m-%d')
        if date_log < limit:
            log.unlink()

# Вызов функции cleanup_old_logs и удаление старых логов
cleanup_old_logs()

# Создание переменной с данными
data = download_data()

# Создание функции для проверки валидности значений и записи валидных значений в список result для дальнейшей загрузки в БД
def process_records(data):
    processed_records = []

    for line in data:
        # Проверка валидности user_id
        if 'lti_user_id' not in line:
            logging.warning('Попытка пропущена. Отсутствует поле lti_user_id')
            continue
        elif not isinstance(line['lti_user_id'] , str):
            logging.warning('Попытка пропущена. Поле lti_user_id не является строкой')
            continue
        elif line['lti_user_id'].strip() == '':
            logging.warning('Попытка пропущена. Поле lti_user_id пустая строка')
            continue
        else:
            user_id = line['lti_user_id']

        # Проверка валидности attempt_type
        if 'attempt_type' not in line:
            logging.warning('Попытка пропущена. Отсутствует поле attempt_type')
            continue
        elif line['attempt_type'] not in ('submit', 'run'):
            logging.warning('Попытка пропущена. Поле attempt_type не содержит значение run, submit')
            continue
        else:
            attempt_type = line['attempt_type']

        # Проверка валидности is_correct
        if 'is_correct' not in line:
            logging.warning('Попытка пропушена. Отсутствует поле is_correct')
            continue
        elif attempt_type == 'run' and line['is_correct'] != None:
            logging.warning('Попытка пропушена. Поле is_correct при run содержит некорректные данные')
            continue
        elif attempt_type == 'submit' and line['is_correct'] not in (0, 1):
            logging.warning('Попытка пропушена. Поле is_correct при submit содержит некорректные данные')
            continue
        else:
            is_correct = line['is_correct']

        # Проверка валидности created_at
        if 'created_at' not in line:
            logging.warning('Попытка пропушена. Отсутствует поле created_at')
            continue
        elif not isinstance(line['created_at'], str):
            logging.warning('Попытка пропушена. Поле created_at не является строкой')
            continue
        try:
            created_at = dt.datetime.strptime(line['created_at'], '%Y-%m-%d %H:%M:%S.%f')
        except ValueError as err:
            logging.warning(f'Попытка пропущена. Некрппектная дата в created_at')
            continue

        # Проверка валидности oauth_consumer_key
        if 'passback_params' not in line:
            logging.warning('Попытка пропушена. Отсутствует поле passback_params')
            continue
        elif not isinstance(line['passback_params'], str):
            logging.warning('Попытка пропушена. Поле passback_params не является строкой')
            continue
        else:
            match_oauth_consumer_key = re.search(r"'oauth_consumer_key'\: '([^']*)'", line['passback_params'])
            if match_oauth_consumer_key is None:
                logging.warning('Попытка пропушена. Поле oauth_consumer_key отсутствует или имеет неожиданный формат')
                continue
            oauth_consumer_key = match_oauth_consumer_key.group(1)

        # Проверка валидности lis_result_sourcedid
        if 'passback_params' not in line:
            logging.warning('Попытка пропушена. Отсутствует поле passback_params')
            continue
        elif not isinstance(line['passback_params'], str):
            logging.warning('Попытка пропушена. Поле passback_params не является строкой')
            continue
        else:
            match_lis_result_sourcedid = re.search(r"'lis_result_sourcedid'\: '([^']*)'", line['passback_params'])
            if match_lis_result_sourcedid is None:
                logging.warning('Попытка пропушена. Поле lis_result_sourcedid отсутствует или имеет неожиданный формат')
                continue
            lis_result_sourcedid = match_lis_result_sourcedid.group(1)
            if lis_result_sourcedid == '':
                logging.warning('Попытка пропущена. Поле lis_result_sourcedid содержит пустую строку')
                continue

            # Проверка равности user_id с окончанием lis_result_sourcedid
            tail_match = re.search(r'\:([^:]+)$', lis_result_sourcedid)
            if tail_match is None:
                logging.warning('Попытка пропущена. В lis_result_sourcedid нет идентификатора после последнего двоеточия')
                continue
            elif user_id != tail_match.group(1):
                logging.warning('Попытка пропущена. lti_user_id не совпадает с идентификатором в конце lis_result_sourcedid')
                continue

            # Проверка валидности lis_outcome_service_url
            if 'passback_params' not in line:
                logging.warning('Попытка пропущена. Отсутствует поле passback_params')
                continue
            elif not isinstance(line['passback_params'], str):
                logging.warning('Попытка пропушена. Поле passback_params не является строкой')
                continue
            else:
                match_lis_outcome_service_url = re.search(r"'lis_outcome_service_url'\: '([^']*)'", line['passback_params'])
                if match_lis_outcome_service_url is None:
                    logging.warning('Попытка пропущена. Поле lis_outcome_service_url отсутствует или имеет неожиданный формат')
                    continue
                lis_outcome_service_url = match_lis_outcome_service_url.group(1)
                if not re.match(r'https://[^/\s?#]+', lis_outcome_service_url):
                    logging.warning('Попытка пропущена. В lis_outcome_service_url ожидается https:// с непустым хостом')
                    continue

            # Сборка данных при отсутствии невалидных значений
            processed_record = {
                'user_id': line['lti_user_id'],
                'attempt_type': line['attempt_type'],
                'is_correct': line['is_correct'],
                'created_at': created_at,
                'oauth_consumer_key': oauth_consumer_key,
                'lis_result_sourcedid': lis_result_sourcedid,
                'lis_outcome_service_url': lis_outcome_service_url
            }

            processed_records.append(processed_record)

    return processed_records

def load_records(processed_records):
    # Проверка списка на пустоту
    if len(processed_records) == 0:
        logging.info('Данные для загрузки в базу данных отсутствуют')
        return
    # Подключение к базе данных
    logging.info('Началось подключение к базе данных')
    connection = psycopg2.connect(
        host = 'localhost',
        port = '5432',
        database = 'grader_project',
        user = 'sergejpanfilov'
    )
    cursor = connection.cursor()

    # Загрузка данных в базу данных
    insert_query = '''
        INSERT INTO grader_attempts (user_id, oauth_consumer_key, lis_result_sourcedid, lis_outcome_service_url, is_correct, attempt_type, created_at)
        VALUES (%(user_id)s, %(oauth_consumer_key)s, %(lis_result_sourcedid)s, %(lis_outcome_service_url)s, %(is_correct)s, %(attempt_type)s, %(created_at)s)
'''
    # Удаление данных с базы данных
    logging.info('Началась очистка базы данных')
    try:
        cursor.execute('TRUNCATE TABLE grader_attempts')
        
        # Добавление данных в базу данных
        logging.info('Началась загрузка данных в базу данных')
        for line in processed_records:
            cursor.execute(insert_query, line)
        connection.commit()
        logging.info('Загрузка данных в базу данных завершена')
    except psycopg2.Error:
        logging.error('Не удалось загрузить данные в базу данных')
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


processed_data = process_records(data)

logging.info(f'Данные проверены. Количество валидных значений: {len(processed_data)}. Количество невалидных значений: {len(data) - len(processed_data)}')

load_records(processed_data)
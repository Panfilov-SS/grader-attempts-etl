import requests
import psycopg2
import re
import datetime as dt
import logging

# Создание функции подключения по API и получения данных
def download_data(api_url = "https://api.itresume.ru/statistics/"):
    params = {
        'client': 'Skillfactory',
        'client_key': 'M2MGWS',
        'start': '2025-01-01 00:00:00.000000',
        'end': '2025-01-02 00:00:00.000000'
    }
    try:
        response = requests.get(api_url, params=params)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError as err:
        raise err
    except requests.exceptions.HTTPError as err:
        raise err

# Создание переменной с данными
data = download_data()

# Создание функции для проверки валидности значений и записи валидных значений в список result для дальнейшей загрузки в БД
def process_records(data):
    processed_records = []

    for line in data:
        # Проверка валидности user_id
        if 'lti_user_id' not in line:
            # Добавить запись в лог
            continue
        elif not isinstance(line['lti_user_id'] , str):
            # Добавить запись в лог
            continue
        elif line['lti_user_id'].strip() == '':
            # Добавить запись в лог
            continue
        else:
            user_id = line['lti_user_id']

        # Проверка валидности attempt_type
        if 'attempt_type' not in line:
            # Добавить запись в лог
            continue
        elif line['attempt_type'] not in ('submit', 'run'):
            # Добавить запись в лог
            continue
        else:
            attempt_type = line['attempt_type']

        # Проверка валидности is_correct
        if 'is_correct' not in line:
            # Добавить запись в лог
            continue
        elif attempt_type == 'run' and line['is_correct'] != None:
            # Добавить запись в лог
            continue
        elif attempt_type == 'submit' and line['is_correct'] not in (0, 1):
            # Добавить запись в лог
            continue
        else:
            is_correct = line['is_correct']

        # Проверка валидности created_at
        if 'created_at' not in line:
            # Добавить запись в лог
            continue
        elif not isinstance(line['created_at'], str):
            # Добавить запись в лог
            continue
        try:
            created_at = dt.datetime.strptime(line['created_at'], '%Y-%m-%d %H:%M:%S.%f')
        except ValueError as err:
            # Добавить запись в лог
            continue

        # Проверка валидности oauth_consumer_key
        if 'passback_params' not in line:
            # Добавить запись в лог
            continue
        elif not isinstance(line['passback_params'], str):
            # Добавить запись в лог
            continue
        else:
            match_oauth_consumer_key = re.search(r"'oauth_consumer_key'\: '([^']*)'", line['passback_params'])
            if match_oauth_consumer_key is None:
                # Добавить запись в лог
                continue
            oauth_consumer_key = match_oauth_consumer_key.group(1)

        # Проверка валидности lis_result_sourcedid
        if 'passback_params' not in line:
            # Добавить запись в лог
            continue
        elif not isinstance(line['passback_params'], str):
            # Добавить запись в лог
            continue
        else:
            match_lis_result_sourcedid = re.search(r"'lis_result_sourcedid'\: '([^']*)'", line['passback_params'])
            if match_lis_result_sourcedid is None:
                # Добавить запись в лог
                continue
            lis_result_sourcedid = match_lis_result_sourcedid.group(1)
            if lis_result_sourcedid == '':
                # Добавить запись в лог
                continue

            # Проверка равности user_id с окончанием lis_result_sourcedid
            tail_match = re.search(r'\:([^:]+)$', lis_result_sourcedid)
            if tail_match is None:
                # Добавить запись в лог
                continue
            elif user_id != tail_match.group(1):
                # Добавить запись в лог
                continue

            # Проверка валидности lis_outcome_service_url
            if 'passback_params' not in line:
                # Добавить запись в лог
                continue
            elif not isinstance(line['passback_params'], str):
                # Добавить запись в лог
                continue
            else:
                match_lis_outcome_service_url = re.search(r"'lis_outcome_service_url'\: '([^']*)'", line['passback_params'])
                if match_lis_outcome_service_url is None:
                    # Добавить запись в лог
                    continue
                lis_outcome_service_url = match_lis_outcome_service_url.group(1)
                if not re.match(r'https://[^/\s?#]+', lis_outcome_service_url):
                    # Добавить запись в лог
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
        print('Данные отсутствуют')
        return
    # Подключение к базе данных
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
    cursor.execute('TRUNCATE TABLE grader_attempts')
    
    # Добавление данных в базу данных
    for line in processed_records:
        cursor.execute(insert_query, line)
    connection.commit()
    cursor.close()
    connection.close()

processed_data = process_records(data)
load_records(processed_data)
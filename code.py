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
        'start': '2025-12-01 00:00:00.000000',
        'end': '2025-12-02 00:00:00.000000'
    }
    try:
        response = requests.get(api_url, params=params)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError as err:
        return err
    except requests.exceptions.HTTPError as err:
        return err

# Создание переменной с данными
data = download_data()

# Создание функции для проверки валидности значений и записи валидных значений в список result для дальнейшей загрузки в БД
def process_records(data):
    result = []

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
        elif not isinstance(line['attempt_type'], str):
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
        if 'oauth_consumer_key' not in line['passback_params']:
            # Добавить запись в лог
            continue
        else:
            oauth_consumer_key = re.search(r"'oauth_consumer_key'\: '([^']*)'", line['passback_params']).group(1)

        # Проверка валидности lis_result_sourcedid
        if 'passback_params' not in line:
            # Добавить запись в лог
            continue
        elif not isinstance(line['passback_params'], str):
            # Добавить запись в лог
            continue
        else:
            match = re.search(r"'lis_result_sourcedid'\: '([^']*)'", line['passback_params'])
            if match is None:
                # Добавить запись в лог
                continue
            lis_result_sourcedid = match.group(1)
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

            # Проверка валидности 







        print(user_id, attempt_type, is_correct, created_at, oauth_consumer_key, lis_result_sourcedid, sep='============')

print(process_records(data))



        
        
    
        # oauth_consumer_key = re.search(r"'oauth_consumer_key'\: '([^']*)'", line['passback_params']).group(1)
        # lis_result_sourcedid = re.search(r"'lis_result_sourcedid'\: '([^']*)'", line['passback_params']).group(1)
        # lis_outcome_service_url = re.search(r"'lis_outcome_service_url'\: '([^']*)'", line['passback_params']).group(1)





# test_data = {
#     'lti_user_id': '30d79d5d7a5555d70e669f0ac9857a10', 
#     'passback_params': 
#         "{'oauth_consumer_key': '', "
#         "'lis_result_sourcedid': 'course-v1:skillfactory+UNI-PYDATA+2025:lms.skillfactory.ru-9d00de18e86e45d0890dba6756ac0d2b:30d79d5d7a5555d70e669f0ac9857a10', "
#         "'lis_outcome_service_url': 'https://lms.skillfactory.ru/courses/course-v1:skillfactory+UNI-PYDATA+2025/xblock/block-v1:skillfactory+UNI-PYDATA+2025+type@lti+block@9d00de18e86e45d0890dba6756ac0d2b/handler_noauth/grade_handler'}", 
#     'is_correct': 1, 
#     'attempt_type': 'submit', 
#     'created_at': '2025-12-01 20:08:48.474975'}


# if user_id != re.search(r'\:([^:]+)$', lis_result_sourcedid).group(1):
#     print('Нет совпадений')
# else:
#     print('Все окей')

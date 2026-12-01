import os
import threading
from functools import lru_cache
from flask import Flask, request, jsonify
from flask_cors import CORS
import joblib
import cv2
import numpy as np
from ai_edge_litert.interpreter import Interpreter  # Runtime ligero de TFLite (sin TensorFlow completo)

app = Flask(__name__)
CORS(app) # Habilitamos CORS para Angular

# --- 1. CONFIGURACIÓN DE RUTAS SEGURAS ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
banana_model_path = os.path.join(BASE_DIR, 'modelos', 'banana_leaf_disease_model.tflite')
rice_model_path = os.path.join(BASE_DIR, 'modelos', 'arroz_modelo.pkl')
# coffee_model_path = os.path.join(BASE_DIR, 'modelos', 'coffee_leaf_disease_model.h5')

banana_classes = ['cordana', 'healthy', 'pestalotiopsis', 'sigatoka']
rice_fixed_size = (100, 100)
rice_classes = ['Saludable', 'ManchaMarron', 'Tizon']
# coffee_classes = ['healthy', 'miner', 'rust']

# --- 2. CARGA DE MODELOS (una sola vez por proceso) ---
# Cada modelo se carga la primera vez que se usa y queda en memoria para las
# siguientes peticiones. Así el servidor arranca rápido y no se vuelve a leer
# el archivo del disco en cada predicción.
_banana_lock = threading.Lock()  # El intérprete de TFLite no es seguro entre hilos

@lru_cache(maxsize=None)
def get_banana_interpreter():
    interpreter = Interpreter(model_path=banana_model_path)
    interpreter.allocate_tensors()
    return interpreter

@lru_cache(maxsize=None)
def get_rice_model():
    return joblib.load(rice_model_path)

# --- 3. FUNCIONES DE PREPROCESAMIENTO ---
def decode_image(img_bytes):
    img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError('No se pudo procesar la imagen.')
    return img

def preprocess_image_banana(img_bytes, target_size=(224, 224)):
    img = decode_image(img_bytes)
    img = cv2.resize(img, target_size)
    img = img / 255.0
    img = np.expand_dims(img, axis=0)
    return img.astype(np.float32)

def preprocess_image(img_bytes, target_size=rice_fixed_size):
    img = decode_image(img_bytes)
    img = cv2.resize(img, target_size)
    img = img / 255.0
    img = cv2.GaussianBlur(img, (5, 5), 0)
    img_array = img.flatten()
    return img_array

# def preprocess_image_coffee(img_bytes, target_size=(224, 224)):
#     img = decode_image(img_bytes)
#     img = cv2.resize(img, target_size)
#     img = img / 255.0
#     img = np.expand_dims(img, axis=0)
#     return img


# --- 4. RUTAS DE LA API ---
@app.route('/', methods=['GET'])
def routeHome():
    return jsonify({"mensaje": "¡API de Inteligencia Artificial conectada y funcionando!"})

@app.route('/banana-disease', methods=['POST'])
def Banana():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    img_bytes = file.read()
    try:
        img_array = preprocess_image_banana(img_bytes)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    interpreter = get_banana_interpreter()
    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    with _banana_lock:
        interpreter.set_tensor(input_details[0]['index'], img_array)
        interpreter.invoke()
        prediction = interpreter.get_tensor(output_details[0]['index'])

    predicted_class = int(np.argmax(prediction, axis=1)[0])
    result = banana_classes[predicted_class]

    return jsonify({'prediction': result})

@app.route('/rice-disease', methods=['POST'])
def Arroz():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    img_bytes = file.read()
    try:
        img_array = preprocess_image(img_bytes)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

    prediction = get_rice_model().predict([img_array])
    result = rice_classes[prediction[0]]

    return jsonify({'prediction': result})

# NOTA: el modelo de café está en formato Keras (.h5). Como el backend ya no
# instala TensorFlow, para reactivarlo hay que convertirlo a .tflite (igual que
# el de banano) y cargarlo con Interpreter, como en get_banana_interpreter().
#
# @app.route('/coffee-disease', methods=['POST'])
# def Cafe():
#     if 'file' not in request.files:
#         return jsonify({'error': 'No file part'}), 400
#
#     file = request.files['file']
#     if file.filename == '':
#         return jsonify({'error': 'No selected file'}), 400
#
#     img_bytes = file.read()
#     try:
#         img_array = preprocess_image_coffee(img_bytes)
#     except ValueError as e:
#         return jsonify({'error': str(e)}), 400
#
#     prediction = get_coffee_model().predict(img_array)
#     predicted_class = int(np.argmax(prediction, axis=1)[0])
#     result = coffee_classes[predicted_class]
#
#     return jsonify({'prediction': result})

if __name__ == '__main__':
    app.run(debug=True)

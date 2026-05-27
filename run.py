# run.py 
import os
from dotenv import load_dotenv

#os.environ['PYTHONDONTWRITEBYTECODE'] = '1'  


load_dotenv()

from app import create_app, db
from app.models import QuestionBank
from app.services.nlp_service import nlp_engine
app = create_app()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
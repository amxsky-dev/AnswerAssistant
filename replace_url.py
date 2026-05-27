import os
import re

template_dir = os.path.join(os.path.dirname(__file__), 'app', 'templates')

for root, _, files in os.walk(template_dir):
    for file in files:
        if file.endswith('.html'):
            filepath = os.path.join(root, file)
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            new_content = re.sub(
                r"url_for\('static',\s*filename=(['\"])(js/|css/)(.*?)\1\)",
                r"asset_url(\1\2\3\1)",
                content
            )

            # Inject security.js before </head> if not exists
            if 'security.js' not in new_content and '</head>' in new_content:
                injection = """  <script src="{{ asset_url('js/security.js') }}"></script>\n</head>"""
                new_content = new_content.replace('</head>', injection)

            if new_content != content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(new_content)
                print(f"Updated {file}")

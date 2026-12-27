from pathlib import Path
import importlib.util
import tempfile

source = Path(__file__).with_name('生成目标过滤器.py')
spec = importlib.util.spec_from_file_location('目标过滤器', source)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
required = 'com.apple.AppStore\ncom.apple.TestFlight\n'

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'targets.txt'
    def accept(text):
        path.write_text(text, encoding='utf-8')
        try:
            return module.load_targets(path)
        except ValueError:
            return None
    assert accept(required) == ['com.apple.AppStore', 'com.apple.TestFlight']
    assert accept(required + 'com.example.target-app\n')[-1] == 'com.example.target-app'
    assert accept(required + '*\n') is None
    assert accept(required + 'com.example.<App>\n') is None
    assert accept(required + 'com.example.target\ncom.example.target\n') is None
    assert accept('com.apple.TestFlight\n') is None
print('目标过滤器正反例全部通过。')

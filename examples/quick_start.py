from fileops import FileOps

ops = FileOps()
result = ops.load("sample.txt")
print(result.text)
print(result.metadata)

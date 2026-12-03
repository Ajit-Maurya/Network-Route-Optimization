-- pytest-django creates a throwaway `test_<db>` schema, so the app user needs rights on it.
GRANT ALL PRIVILEGES ON `test\_%`.* TO 'app'@'%';
FLUSH PRIVILEGES;

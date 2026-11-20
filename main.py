from FovesLog import setup_log
setup_log()

from server import Server
s = Server()
s.run()
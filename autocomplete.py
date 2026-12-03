"""Prefix lookup for the live Morse chart; entries retain display order."""


class AutocompleteTrie:
    class Node:
        def __init__(self):
            self.children = {}
            self.matches = []

    def __init__(self, entries):
        self.root = self.Node()
        for label, code in entries:
            node = self.root
            entry = (label, code)
            node.matches.append(entry)
            for symbol in code:
                if symbol not in node.children:
                    node.children[symbol] = self.Node()
                node = node.children[symbol]
                node.matches.append(entry)

    def suggest(self, prefix):
        node = self.root
        for symbol in prefix:
            node = node.children.get(symbol)
            if node is None:
                return ()
        return tuple(node.matches)

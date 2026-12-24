import pins
(pins.J/'partners.sha256').write_text(''.join(h+'  '+k+'\n' for k,h in sorted(pins.expected().items())))
pins.verify()

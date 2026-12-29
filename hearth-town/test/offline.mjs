import net from 'node:net';
import { syncBuiltinESMExports } from 'node:module';

const deny = () => { throw new Error('Network or server attempted during offline check'); };
net.Socket.prototype.connect = deny;
net.Server.prototype.listen = deny;
globalThis.fetch = deny;
syncBuiltinESMExports();

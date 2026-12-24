import xml.etree.ElementTree as ET, numpy as np
def load(p):
    return np.array([[float(q.get(k)) for k in ('t','x','y','z','fov','rx','ry','rz')] for q in ET.parse(p).getroot().iter('p')])

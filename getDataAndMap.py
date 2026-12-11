# Combo script that grabs all the values that need maps, and then generates the maps.

import getDataToMap
import applyBasicMap

if __name__ == '__main__':
    getDataToMap.getDataTopMap()
    applyBasicMap.applyBasicMap()

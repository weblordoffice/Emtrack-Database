import generateNewAzureValues
import AddNewAzureValues

# Combo script that collects the values that need added to azure, and adds them. This should only be done once.

if __name__ == '__main__':
    generateNewAzureValues.generateAzureValues()
    AddNewAzureValues.addAzureValues()
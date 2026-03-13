import keyring

def get_credential(credential_name, user_name):
    cred = None
    try:
        cred = keyring.get_credential(credential_name, user_name)
    except Exception as e:
        print(f"Error retrieving passkey: {e}")
    
    return cred    
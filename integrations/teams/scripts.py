import textwrap
from typing import List
from dotenv import load_dotenv
import os

load_dotenv()


def is_onshore_or_offshore_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred | Out-Null

            Write-Output "Checking State or Province:"

            $stateOrProvince = Get-CsOnlineUser -Identity "{user_email}" | Select-Object StateOrProvince 
            $stateOrProvince = $stateOrProvince.StateOrProvince 
            if($stateOrProvince -eq "Offsite"){{
                Write-Output "The person belongs to Offshore"
            }}
            else{{
                Write-Output "The person belongs to Onshore"
            }}

        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()

    return ps_script


def assign_new_work_phone_script(teams_token, graph_token, user_email, phone_number) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null
            Set-CsPhoneNumberAssignment -Identity {user_email} -PhoneNumber {phone_number} -PhoneNumberType DirectRouting

            Write-Output "The user {user_email} has been assigned with the new work phone number {phone_number} successfully."
        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()
    
    return ps_script


def assign_dialpad_policy_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null

            $isDialPadPolicyEnabled = Get-CsOnlineUser -Identity "{user_email}" | Select-Object TenantDialPlan
            $isDialPadPolicyEnabled = $isDialPadPolicyEnabled.TenantDialPlan

            if($isDialPadPolicyEnabled){{
                Write-Output "DialPad Policy is already enabled for user {user_email}"
            }}

            else{{
                Write-Output "DialPad Policy is currently disabled for user {user_email}. Proceeding to enable it now."

                Grant-CsTenantDialPlan -Identity "{user_email}" -PolicyName TeamsDialPlan
                Write-Output "DialPad Policy has now been enabled for user {user_email}"
            }}

        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()
    
    return ps_script


def assign_teams_upgrade_policy_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{                  
            Connect-MicrosoftTeams -Credential $Cred | Out-Null

            Grant-CsTeamsUpgradePolicy -Identity "{user_email}" -PolicyName UpgradeToTeams
            Write-Output "Teams Upgrade Policy has now been assigned to user {user_email}"
        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()
    
    return ps_script


def enable_enterprise_voice_policy_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null

            $isEnterpriseVoiceEnabled = Get-CsOnlineUser -Identity "{user_email}" | Select-Object EnterpriseVoiceEnabled
            $isEnterpriseVoiceEnabled = $isEnterpriseVoiceEnabled.EnterpriseVoiceEnabled

            if($isEnterpriseVoiceEnabled){{
                Write-Output "Enterprise Voice Policy is already enabled for user {user_email}"
            }}

            else{{
                Write-Output "Enterprise Voice Policy is currently disabled for user {user_email}. Proceeding to enable it now."

                Set-CsPhoneNumberAssignment -Identity "{user_email}" -EnterpriseVoiceEnabled $true
                Write-Output "Enterprise Voice Policy has now been enabled for user {user_email}"
            }}

        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()

    return ps_script


def check_work_phone_number_assignment_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

                

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null
            Write-Output "---Checking work phone number assignment---"
            $phoneNumber = Get-CsOnlineUser -Identity "{user_email}" | Select-Object TelephoneNumbers
            
            $numbers = $phoneNumber.TelephoneNumbers |
                    Where-Object {{ $_ }}|                        
                    Select-Object -ExpandProperty TelephoneNumber -ErrorAction Ignore |
                    Where-Object {{ -not [string]::IsNullOrWhiteSpace($_) }}  

            Write-Output ( (($numbers -join "`n") -replace '^\\s*$', 'No phone number assigned'))

        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()

    return ps_script


def check_enterprise_voice_policy_assignment_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null

            $isEnterpriseVoiceEnabled = Get-CsOnlineUser -Identity "{user_email}" | Select-Object EnterpriseVoiceEnabled
            $isEnterpriseVoiceEnabled = $isEnterpriseVoiceEnabled.EnterpriseVoiceEnabled

            if($isEnterpriseVoiceEnabled){{
                Write-Output "Enterprise Voice Policy is already enabled for user {user_email}"
            }}

            else{{
                Write-Output "Enterprise Voice Policy is currently disabled for user {user_email}."
            }}
        }}

        catch {{
            Write-Error $_
        }}

        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()

    return ps_script


def check_dialpad_policy_assignment_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null

            $isDialPadPolicyEnabled = Get-CsOnlineUser -Identity "{user_email}" | Select-Object TenantDialPlan
            $isDialPadPolicyEnabled = $isDialPadPolicyEnabled.TenantDialPlan

            if($isDialPadPolicyEnabled){{
                Write-Output "DialPad Policy is already enabled for user {user_email}"
            }}

            else{{
                Write-Output "DialPad Policy is currently disabled for user {user_email}."
            }}

        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()
    
    return ps_script


def reassign_same_phone_number_and_policy_script(teams_token, graph_token, user_email) -> str:
    exchange_username = os.getenv("MICROSOFT_EXCHANGE_USERID")
    exchange_password = os.getenv("MICROSOFT_EXCHANGE_PASSWORD")

    ps_script = textwrap.dedent(f"""
        function Convert-PlainToSecureString {{
            param(
                [Parameter(Mandatory = $true)]
                [string]$Plain
            )

            $ss = New-Object System.Security.SecureString
            $Plain.ToCharArray() | ForEach-Object {{ [void]$ss.AppendChar($_) }}
            $ss.MakeReadOnly()
            return $ss
        }}

        
        $SecurePassword = Convert-PlainToSecureString -Plain "{exchange_password}"
        $Cred           = New-Object System.Management.Automation.PSCredential ("{exchange_username}", $SecurePassword)

        try {{
            Connect-MicrosoftTeams -Credential $Cred |Out-Null

            $phoneNumber = Get-CsOnlineUser -Identity "{user_email}" | Select-Object TelephoneNumbers
            $numbers = $phoneNumber.TelephoneNumbers |
                    Where-Object {{ $_ }}|                        
                    Select-Object -ExpandProperty TelephoneNumber -ErrorAction Ignore |
                    Where-Object {{ -not [string]::IsNullOrWhiteSpace($_) }}  

            Get-CsOnlineUser -Identity {user_email} | Grant-CsOnlineVoiceRoutingPolicy -PolicyName "Voice_Route_Policy SCE US"
            Write-Output "Voice Policy has been added successfully."       
 
            Set-CsPhoneNumberAssignment -Identity {user_email} -PhoneNumber $numbers -PhoneNumberType DirectRouting
            Write-Output "Teams number has been assigned successfully."

            Grant-CsTenantDialPlan -Identity {user_email} -PolicyName TeamsDialPlan
            Write-Output "Dialpad Policy has been added successfully."  

            Grant-CsTeamsUpgradePolicy -Identity {user_email} -PolicyName UpgradeToTeams
            Write-Output "Teams Upgrade Policy has been added successfully."

            Set-CsPhoneNumberAssignment -Identity {user_email} -EnterpriseVoiceEnabled $true
            Write-Output "Enterprise Voice Policy has been added successfully."         
        }}
        catch {{
            Write-Error $_
        }}
        finally {{
            Disconnect-MicrosoftTeams -Confirm:$false 2>$null | Out-Null
        }}
    """).strip()
    
    return ps_script
